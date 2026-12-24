import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

TEST_URL = os.getenv("TEST_DATABASE_URL")
if not TEST_URL:
    pytest.skip("Set TEST_DATABASE_URL to run the API tests", allow_module_level=True)

# Everything happens in a throwaway schema, so existing tables are never touched
SCHEMA = f"test_{uuid.uuid4().hex}"
os.environ.update(
    DATABASE_URL=make_conninfo(TEST_URL, options=f"-c search_path={SCHEMA}"),
    ANTHROPIC_API_KEY="test",
    STRIPE_WEBHOOK_SECRET="whsec_test",
)
with psycopg.connect(TEST_URL) as conn:
    conn.execute(f"CREATE SCHEMA {SCHEMA}")
    conn.execute(f"SET search_path = {SCHEMA}")
    for role in ("anon", "authenticated", "service_role"):  # Supabase has these built in
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
            conn.execute(f"CREATE ROLE {role}")
    for path in sorted((Path(__file__).parent.parent / "supabase" / "migrations").glob("*.sql")):
        conn.execute(path.read_text())

import main


@pytest.fixture(scope="module", autouse=True)
def drop_schema():
    yield
    main.db.pool.close()
    with psycopg.connect(TEST_URL) as conn:
        conn.execute(f"DROP SCHEMA {SCHEMA} CASCADE")


client = TestClient(main.app)
user = {"id": ""}
main.app.dependency_overrides[main.get_current_user] = lambda: user["id"]


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture(autouse=True)
def fresh_user(request):
    user["id"] = request.node.name


def import_exam(hours=8, due=9):
    r = client.post("/classes/import", json={"class_name": "Bio", "tasks": [
        {"title": "Midterm", "type": "exam", "due_date": day(due), "estimated_hours": hours,
         "topics": ["Chapter 3", "Chapter 4"]}]})
    assert r.status_code == 200, r.text
    return r.json()["class_id"]


def blocks():
    return client.get("/plan").json()["blocks"]


def test_finish_move_skip_and_reset():
    import_exam()
    b = blocks()[0]
    base = {k: b[k] for k in ("task_id", "date", "start", "hours", "focus", "topics")}
    sid = client.post("/sessions", json={**base, "done": True}).json()["id"]
    assert [x["focus"] for x in blocks() if x["done"]] == [b["focus"]]
    assert sum(x["hours"] for x in blocks()) == 8
    assert client.patch(f"/sessions/{sid}", json={"done": False}).status_code == 200

    b = next(x for x in blocks() if x["id"] is None)
    moved = client.post("/sessions", json={"task_id": b["task_id"], "date": day(1), "start": 600,
                                           "hours": b["hours"], "moved_from": b["date"]}).json()["id"]
    now = blocks()
    assert any(x["id"] == moved and x["start"] == 600 for x in now)
    assert not any(x["date"] == b["date"] for x in now)
    assert sum(x["hours"] for x in now) == 8

    client.post("/sessions/skip", json={"task_id": b["task_id"], "date": day(1)})
    assert not any(x["date"] == day(1) for x in blocks())
    assert client.delete(f"/sessions/{sid}").status_code == 200
    assert client.post("/sessions", json={**base, "date": day(9)}).status_code == 400


def test_other_users_are_locked_out():
    cid = import_exam()
    b = blocks()[0]
    sid = client.post("/sessions", json={"task_id": b["task_id"], "date": b["date"], "start": 600, "hours": 1}).json()["id"]
    user["id"] = "intruder"
    assert client.post("/tasks", json={"class_id": cid, "title": "x", "type": "quiz", "due_date": day(3)}).status_code == 404
    assert client.post("/sessions", json={"task_id": b["task_id"], "date": day(1), "start": 0, "hours": 1}).status_code == 404
    assert client.patch(f"/sessions/{sid}", json={"done": True}).status_code == 404
    assert client.delete(f"/sessions/{sid}").status_code == 404
    assert client.post("/sessions/skip", json={"task_id": b["task_id"], "date": day(1)}).status_code == 404


def test_busy_times():
    import_exam()
    assert client.post("/busy", json={"days": [7], "start": 0, "end": 60}).status_code == 422
    bid = client.post("/busy", json={"label": "Work", "days": list(range(7)), "start": 17 * 60, "end": 24 * 60}).json()["id"]
    assert all(b["start"] + b["hours"] * 60 <= 17 * 60 for b in blocks())
    client.delete(f"/busy/{bid}")
    assert client.get("/plan").json()["busy"] == []


def test_upload_is_a_draft(monkeypatch):
    monkeypatch.setattr(main.syllabus_parser, "parse_syllabus", lambda _: main.syllabus_parser._clean({
        "class_name": "Bio", "tasks": [{"title": "Final", "type": "exam", "due_date": "TBA"}]}))
    r = client.post("/upload", files={"file": ("Bio.PDF", b"x")})
    assert r.json()["tasks"][0]["due_date"] is None
    assert client.get("/classes").json() == []


def test_paid_checkout_unlocks_premium_even_when_events_arrive_backwards():
    def send(kind, obj):
        body = json.dumps({"id": "evt_1", "object": "event", "type": kind, "data": {"object": obj}})
        t = int(time.time())
        sig = hmac.new(b"whsec_test", f"{t}.{body}".encode(), hashlib.sha256).hexdigest()
        r = client.post("/upgrade/webhook", content=body, headers={"stripe-signature": f"t={t},v1={sig}"})
        assert r.status_code == 200, r.text

    premium = lambda: client.get("/plan/limits").json()["premium"]
    send("customer.subscription.created", {"id": "sub_1", "object": "subscription", "customer": "cus_1", "status": "active"})
    assert not premium()
    send("checkout.session.completed", {"id": "cs_1", "object": "checkout.session", "customer": "cus_1",
                                        "client_reference_id": user["id"], "payment_status": "paid"})
    assert premium()
    send("customer.subscription.deleted", {"id": "sub_1", "object": "subscription", "customer": "cus_1"})
    assert not premium()


def test_tasks_settings_time_off_and_delete():
    cid = import_exam()
    task = client.post("/tasks", json={"class_id": cid, "title": "Essay", "type": "project",
                                       "due_date": day(12), "estimated_hours": 3, "topics": ["Draft"]}).json()
    assert (task["due_date"], task["topics"], task["class_name"]) == (day(12), ["Draft"], "Bio")
    edited = client.patch(f"/tasks/{task['id']}", json={"topics": ["Outline", "Draft"], "estimated_hours": 4}).json()
    assert (edited["topics"], edited["estimated_hours"], edited["title"]) == (["Outline", "Draft"], 4, "Essay")
    assert client.patch(f"/tasks/{task['id']}", json={"type": "nonsense"}).status_code == 422
    assert client.post(f"/tasks/{task['id']}/toggle").json()["hidden"] is True
    assert [t["title"] for t in client.get("/tasks").json()] == ["Midterm"]
    assert len(client.get(f"/tasks/sidebar/{cid}").json()) == 2

    assert client.post("/settings/scheduler", json={"daily_cap": 3}).json()["daily_cap"] == 3
    assert client.get("/settings/scheduler").json()["spread_exam"] == 7
    vid = client.post("/vacations", json={"start_date": day(1), "end_date": day(2)}).json()["id"]
    assert client.get("/vacations").json()[0]["end_date"] == day(2)
    client.delete(f"/vacations/{vid}")

    b = blocks()[0]
    client.post("/sessions", json={k: b[k] for k in ("task_id", "date", "start", "hours")} | {"done": True})
    client.delete(f"/classes/{cid}")
    plan = client.get("/plan").json()
    assert plan["tasks"] == plan["blocks"] == plan["vacations"] == []


def test_supabase_public_api_is_locked_out():
    with main.db.pool.connection() as conn:
        rows = conn.execute("""
            SELECT relname, relrowsecurity FROM pg_class
            WHERE relkind = 'r' AND relnamespace = current_schema()::regnamespace
        """).fetchall()
    assert rows and all(r["relrowsecurity"] for r in rows)
