import hashlib
import hmac
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import anthropic
import httpx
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
    monkeypatch.setattr(main.syllabus_parser, "parse_syllabus", lambda *_: main.syllabus_parser._clean({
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


# ── Accounts, reminders and files ────────────────────────────────────────────

@pytest.fixture
def configured(monkeypatch):
    for k in ("CLERK_SECRET_KEY", "RESEND_API_KEY", "CRON_SECRET"):
        monkeypatch.setenv(k, "test")
    monkeypatch.setenv("REMINDER_FROM", "Syllabuddy <hi@example.com>")
    monkeypatch.setenv("API_URL", "https://api.example.com")
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.com")
    monkeypatch.setattr(main.clerk, "verified_email", lambda _: "sam@school.edu")


def test_delete_account_removes_only_that_person(configured, monkeypatch):
    import_exam()
    client.post("/busy", json={"days": [1], "start": 0, "end": 60})
    client.put("/reminders", json={"timezone": "America/Chicago", "hour": 8})
    main.db.set_setting("user_id", user["id"], user_id="stripe:cus_gone")
    me, calls = user["id"], []
    user["id"] = "neighbor"
    import_exam()
    user["id"] = me
    monkeypatch.setattr(main.stripe, "api_key", "sk_test")
    monkeypatch.setattr(main.stripe.Customer, "delete", lambda c: calls.append(c))
    monkeypatch.setattr(main.clerk, "delete_user", lambda u: calls.append(u))

    assert client.get("/account/export").json()["reminders"]["email"] == "sam@school.edu"
    assert client.delete("/account").status_code == 200
    assert calls == ["cus_gone", me]
    left = client.get("/account/export").json()
    assert not (left["classes"] or left["tasks"] or left["busy"] or left["reminders"])
    assert main.db.stripe_customers(me) == []
    user["id"] = "neighbor"
    assert len(client.get("/classes").json()) == 1


def test_nothing_is_deleted_if_billing_cant_be_stopped(configured, monkeypatch):
    import_exam()
    main.db.set_setting("user_id", user["id"], user_id="stripe:cus_stuck")
    monkeypatch.setattr(main.stripe, "api_key", "sk_test")

    def fail(_):
        raise main.stripe.APIConnectionError("down")
    monkeypatch.setattr(main.stripe.Customer, "delete", fail)
    assert client.delete("/account").status_code == 502
    assert len(client.get("/classes").json()) == 1


def test_reminder_email_sends_once_a_day(configured, monkeypatch):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    if now.hour > 20:
        pytest.skip("too close to midnight UTC")
    cid = import_exam()
    client.patch(f"/tasks/{client.get('/tasks').json()[0]['id']}", json={"title": "Mid<b>term"})
    client.post("/settings/scheduler", json={"study_start": 0, "study_end": 1440, "daily_cap": 8})
    due = main.db.create_task({"class_id": cid, "title": "Lab 2", "type": "assignment",
                               "due_date": (now.date() + timedelta(days=1)).isoformat(), "description": "", "estimated_hours": 1})
    assert client.put("/reminders", json={"timezone": "Mars/Base", "hour": 8}).status_code == 400
    assert client.put("/reminders", json={"timezone": "UTC", "hour": now.hour}).json()["on"]
    sent = []

    def post(url, **kw):
        sent.append(kw)
        return main.httpx.Response(500 if len(sent) == 1 else 200, request=main.httpx.Request("POST", url))
    monkeypatch.setattr(main.reminders.httpx, "post", post)

    run = lambda secret="test": client.post("/reminders/run", headers={"authorization": f"Bearer {secret}"})
    assert run("wrong").status_code == 401
    assert run().json()["failed"] == 1      # Resend was down
    assert run().json()["sent"] == 1        # so it tries again
    assert run().json() == {"sent": 0, "nothing_today": 0, "failed": 0}
    mail = sent[-1]["json"]
    assert mail["to"] == ["sam@school.edu"] and mail["subject"].startswith("Today at")
    assert "Lab 2" in mail["text"] and "<b>" not in mail["html"]

    link = mail["headers"]["List-Unsubscribe"].strip("<>").removeprefix("https://api.example.com")
    assert client.get(link).status_code == 200 and client.get("/reminders").json()["on"]
    assert client.post(link).status_code == 200 and not client.get("/reminders").json()["on"]


def test_billing_portal(monkeypatch):
    assert client.post("/billing/portal").status_code == 404


def _docx():
    import io
    import docx
    d = docx.Document()
    d.add_paragraph("Biology 101")
    row = d.add_table(rows=1, cols=2).rows[0].cells
    row[0].text, row[1].text = "Feb 13", "Exam 1, chapters 3-5"
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def test_word_scanned_and_broken_files(monkeypatch):
    import io
    from types import SimpleNamespace as NS
    from PIL import Image
    p, seen = main.syllabus_parser, []

    class Stream:
        def __init__(self, **kw): seen.append(kw)
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def get_final_message(self):
            return NS(stop_reason="end_turn", content=[NS(type="thinking"), NS(
                type="text", text='```json\n{"class_name":"Bio","tasks":[{"title":"Exam 1","type":"exam","due_date":"2027-02-13"}]}\n```')])
    monkeypatch.setattr(p.client.messages, "stream", Stream)

    def upload(name, data):
        return client.post("/upload", files={"file": (name, data)})

    assert upload("Bio.docx", _docx()).json()["tasks"][0]["due_date"] == "2027-02-13"
    assert "Feb 13 | Exam 1, chapters 3-5" in seen[-1]["messages"][0]["content"]
    scan = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(scan, "PDF")
    assert upload("scan.pdf", scan.getvalue()).status_code == 200
    assert seen[-1]["messages"][0]["content"][0]["type"] == "document"
    long = io.BytesIO()
    pages = [Image.new("RGB", (50, 50), "white") for _ in range(31)]
    pages[0].save(long, "PDF", save_all=True, append_images=pages[1:])
    assert "over 30 pages" in upload("long.pdf", long.getvalue()).json()["detail"]
    assert upload("photo.JPG", b"x").status_code == 200
    assert seen[-1]["messages"][0]["content"][0]["source"]["media_type"] == "image/jpeg"
    assert upload("bad.pdf", b"not a pdf").status_code == 422
    assert upload("bad.docx", b"not a zip").status_code == 422
    assert upload("notes.txt", b"hi").status_code == 400


def test_login_tokens(monkeypatch):
    import auth
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    mine, theirs = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    monkeypatch.setattr(auth, "_keys", {"k": mine.public_key()})
    monkeypatch.setattr(auth, "_keys_fetched", time.monotonic())

    def token(key=mine, kid="k", **claims):
        return jwt.encode({"sub": "u1", "exp": time.time() + 60, **claims}, key, algorithm="RS256", headers={"kid": kid})
    assert auth.verify(token(azp="http://localhost:5173")) == "u1"
    for bad in (token(theirs), token(exp=time.time() - 60), token(azp="https://evil.example"), token(kid="other")):
        with pytest.raises(Exception):
            auth.verify(bad)
    with pytest.raises(auth.HTTPException):
        for _ in range(auth.REQUESTS_PER_MINUTE * 2 + 1):
            auth._limit("greedy")


def test_theme_choice_is_saved():
    import re
    from pathlib import Path
    assert client.get("/plan/limits").json()["theme"] is None
    assert client.put("/settings/theme", json={"theme": "green"}).status_code == 200
    assert client.get("/plan/limits").json()["theme"] == "green"
    assert client.put("/settings/theme", json={"theme": "plaid"}).status_code == 422
    # The app and the server have to agree on which themes exist
    js = (Path(__file__).parent.parent / "frontend" / "src" / "themes.js").read_text()
    assert tuple(re.findall(r"^  (\w+): \{$", js, re.M)) == main.THEMES.__args__


def test_beta_mode_lifts_the_class_limit_and_blocks_charges(monkeypatch):
    import_exam()
    second = {"class_name": "Chem", "tasks": []}
    assert client.post("/classes/import", json=second).status_code == 403
    monkeypatch.setenv("BETA_MODE", "true")
    assert client.post("/classes/import", json=second).status_code == 200
    limits = client.get("/plan/limits").json()
    assert limits["beta"] and not limits["premium"]
    assert client.post("/upgrade/checkout").status_code == 403


def test_feedback_is_saved_limited_and_deleted_with_the_account(configured, monkeypatch):
    monkeypatch.setattr(main.clerk, "delete_user", lambda u: None)
    monkeypatch.setattr(main, "FEEDBACK_PER_DAY", 2)
    send = lambda m: client.post("/feedback", json={"message": m, "screen": "week, phone"}).status_code
    assert [send(" "), send("Wrong date"), send("Love it"), send("One more")] == [400, 200, 200, 429]
    assert [f["message"] for f in client.get("/account/export").json()["feedback"]] == ["Wrong date", "Love it"]
    client.delete("/account")
    assert client.get("/account/export").json()["feedback"] == []


def test_no_login_mode_refuses_the_live_database():
    import subprocess
    import sys
    run = lambda host: subprocess.run(
        [sys.executable, "-B", "-c", "import auth"], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True,
        env={**os.environ, "DEV_MODE": "true", "DATABASE_URL": f"postgresql://postgres@{host}/postgres"}, text=True)
    assert "only works with a database on this computer" in run("aws-0.pooler.supabase.com:5432").stderr
    assert run("127.0.0.1:54329").returncode == 0
    del main.app.dependency_overrides[main.get_current_user]
    try:
        assert client.get("/plan").status_code == 401
    finally:
        main.app.dependency_overrides[main.get_current_user] = lambda: user["id"]


def test_running_out_of_credit_does_not_blame_the_file(monkeypatch):
    def refuse(message):
        def stream(**_):
            response = httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com"))
            raise anthropic.BadRequestError(message, response=response, body=None)
        monkeypatch.setattr(main.syllabus_parser.client.messages, "stream", stream)
        return client.post("/upload", files={"file": ("photo.png", b"x", "image/png")}).status_code

    assert refuse("Your credit balance is too low to access the Anthropic API.") == 503
    assert refuse("Could not process image") == 422


def test_uploads_sent_together_cannot_pass_the_daily_limit(monkeypatch):
    reads = []
    monkeypatch.setattr(main.syllabus_parser, "parse_syllabus", lambda *_: reads.append(1) or {"tasks": []})
    upload = lambda _: client.post("/upload", files={"file": ("a.png", b"x", "image/png")}).status_code
    with ThreadPoolExecutor(30) as pool:
        codes = list(pool.map(upload, range(30)))
    assert len(reads) == codes.count(200) == main.UPLOADS_PER_DAY


def test_all_users_together_have_a_daily_upload_limit(monkeypatch):
    monkeypatch.setattr(main.syllabus_parser, "parse_syllabus", lambda *_: {"tasks": []})
    monkeypatch.setattr(main, "ALL_UPLOADS_PER_DAY", 0)
    assert client.post("/upload", files={"file": ("a.png", b"x", "image/png")}).status_code == 503


@pytest.mark.parametrize("path, body", [
    ("/vacations", {"start_date": "0001-01-01", "end_date": "9999-12-31"}),
    ("/classes/import", {"class_name": "A", "tasks": [
        {"title": "a", "type": "exam", "due_date": "9999-12-01", "estimated_hours": 1}]}),
    ("/classes/import", {"class_name": "A" * 201, "tasks": []}),
    ("/classes/import", {"class_name": "A", "tasks": [
        {"title": "a", "type": "exam", "due_date": day(5), "estimated_hours": 1}] * 301}),
    ("/settings/scheduler", {"spread_exam": 1e9}),
    ("/settings/scheduler", {"daily_cap": -5}),
])
def test_unreasonable_values_are_refused(path, body):
    assert client.post(path, json=body).status_code == 422


def test_huge_requests_are_refused():
    assert client.post("/classes/import", content=b"x" * 2_000_000).status_code == 413
    chunks = (b"x" * 100_000 for _ in range(20))  # no length given up front
    headers = {"content-type": "application/json"}
    assert client.post("/classes/import", content=chunks, headers=headers).status_code == 413
    assert client.get("/openapi.json").status_code == 404


def test_items_without_a_date_wait_until_they_get_one():
    item = {"title": "Midterm", "type": "exam", "estimated_hours": 4}
    dated = {**item, "title": "Final", "due_date": day(20)}
    assert client.post("/classes/import", json={
        "class_name": "Economics", "tasks": [{**item, "due_date": None}, dated]}).status_code == 200

    plan = client.get("/plan").json()
    assert [t["title"] for t in plan["tasks"]] == ["Final"]
    assert {b["task_title"] for b in plan["blocks"]} == {"Final"}
    [waiting] = plan["undated"]
    assert client.post("/sessions", json={
        "task_id": waiting["id"], "date": day(1), "start": 600, "hours": 1}).status_code == 400

    client.patch(f"/tasks/{waiting['id']}", json={"due_date": day(10)})
    plan = client.get("/plan").json()
    assert plan["undated"] == []
    assert {b["task_title"] for b in plan["blocks"]} == {"Midterm", "Final"}
