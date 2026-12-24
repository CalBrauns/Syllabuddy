import json
import os
from datetime import date, timedelta
from typing import Annotated
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import stripe

import database as db
import parser as syllabus_parser
import scheduler
from auth import get_current_user
from models import TaskType

Date = date  # for models that have a field named `date`

stripe.api_key        = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRICE_ID       = os.getenv("STRIPE_PRICE_ID", "")
FRONTEND_URL          = os.getenv("FRONTEND_URL", "http://localhost:5173")

app = FastAPI(title="Syllabuddy API")

_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_premium(user_id: str) -> bool:
    return db.get_setting("premium", user_id=user_id) == "true"

def _max_classes(user_id: str) -> int:
    return 9999 if _is_premium(user_id) else 1


# ── Classes ──────────────────────────────────────────────────────────────────

@app.get("/classes")
def list_classes(user_id: str = Depends(get_current_user)):
    return db.get_classes(user_id)


@app.delete("/classes/{class_id}")
def remove_class(class_id: int, user_id: str = Depends(get_current_user)):
    db.delete_class(class_id, user_id)
    return {"ok": True}


# ── Upload + Parse ───────────────────────────────────────────────────────────

MAX_PDF_BYTES = 10 * 1024 * 1024
UPLOADS_PER_DAY = 20


def _check_class_limit(user_id: str):
    if db.get_class_count(user_id) >= _max_classes(user_id):
        raise HTTPException(
            status_code=403,
            detail="Free plan is limited to 1 class. Upgrade to Syllabuddy Premium for unlimited classes.",
        )


@app.post("/upload")
def upload_syllabus(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user),
):
    """Read a syllabus and return a draft. Nothing is saved until /classes/import."""
    _check_class_limit(user_id)
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    pdf_bytes = file.file.read(MAX_PDF_BYTES + 1)
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="That file is over 10 MB.")

    # Each upload costs an AI call, and drafts don't count toward the class limit
    day, _, count = db.get_setting("uploads", user_id=user_id).partition(":")
    used = int(count) if day == date.today().isoformat() else 0
    if used >= UPLOADS_PER_DAY:
        raise HTTPException(status_code=429, detail="That's a lot of uploads for one day. Try again tomorrow.")
    db.set_setting("uploads", f"{date.today().isoformat()}:{used + 1}", user_id=user_id)

    try:
        return syllabus_parser.parse_syllabus(pdf_bytes)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class ImportTask(BaseModel):
    title: str = Field(min_length=1)
    type: TaskType
    due_date: date
    description: str = ""
    estimated_hours: float = Field(gt=0, le=100)
    topics: list[str] = []


class ClassImport(BaseModel):
    class_name: str = Field(min_length=1)
    tasks: list[ImportTask]


@app.post("/classes/import")
def import_class(body: ClassImport, user_id: str = Depends(get_current_user)):
    _check_class_limit(user_id)
    class_id = db.create_class(
        body.class_name, _next_color(user_id), user_id, [t.model_dump() for t in body.tasks])
    return {"class_id": class_id, "class_name": body.class_name, "task_count": len(body.tasks)}


# ── Tasks ─────────────────────────────────────────────────────────────────────

class TaskCreate(ImportTask):
    class_id: int
    estimated_hours: float = Field(default=1.0, gt=0, le=100)


class TaskEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1)
    type: TaskType | None = None
    due_date: date | None = None
    description: str | None = None
    estimated_hours: float | None = Field(default=None, gt=0, le=100)
    topics: list[str] | None = None


@app.post("/tasks")
def add_task(task: TaskCreate, user_id: str = Depends(get_current_user)):
    if not db.owns_class(task.class_id, user_id):
        raise HTTPException(status_code=404, detail="Class not found.")
    task_id = db.create_task(task.model_dump())
    return db.get_task(task_id, user_id)


@app.get("/tasks")
def list_tasks(
    class_id: int | None = None,
    include_hidden: bool = False,
    user_id: str = Depends(get_current_user),
):
    return db.get_tasks(user_id, class_id, include_hidden=include_hidden)


@app.get("/tasks/sidebar/{class_id}")
def sidebar_tasks(class_id: int, user_id: str = Depends(get_current_user)):
    return db.get_tasks(user_id, class_id, include_hidden=True)


@app.post("/tasks/{task_id}/toggle")
def toggle_task(task_id: int, user_id: str = Depends(get_current_user)):
    hidden = db.toggle_task_hidden(task_id, user_id)
    return {"id": task_id, "hidden": hidden}


@app.delete("/tasks/{task_id}")
def remove_task(task_id: int, user_id: str = Depends(get_current_user)):
    db.delete_task(task_id, user_id)
    return {"ok": True}


@app.patch("/tasks/{task_id}")
def edit_task(task_id: int, fields: TaskEdit, user_id: str = Depends(get_current_user)):
    db.update_task(task_id, fields.model_dump(exclude_none=True), user_id)
    return db.get_task(task_id, user_id)


# ── Study plan ────────────────────────────────────────────────────────────────

@app.get("/plan")
def get_plan(
    week_start: str | None = None,
    today: date | None = None,
    now: int = 0,
    user_id: str = Depends(get_current_user),
):
    # The browser sends its own date: a UTC server is already on tomorrow by
    # evening in the US. Ignore anything that no time zone could explain.
    server_today = date.today()
    if today is None or abs((today - server_today).days) > 1:
        today = server_today
    if week_start:
        monday = date.fromisoformat(week_start)
    else:
        monday = today - timedelta(days=today.weekday())

    all_tasks = db.get_tasks(user_id, include_hidden=True)
    active_tasks = [t for t in all_tasks if not t["hidden"]]
    vacations = db.get_vacations(user_id)
    sched_settings = db.get_scheduler_settings(user_id)
    sessions = db.get_sessions(user_id)
    busy = db.get_busy(user_id)
    plan = scheduler.generate_study_plan(
        active_tasks, today=today, vacations=vacations,
        settings=sched_settings, sessions=sessions,
        busy=busy, skips=db.get_skips(user_id), now=now,
    )

    return {
        "week_start": monday.isoformat(),
        "tasks":      all_tasks,
        "blocks":     scheduler.finished_blocks(all_tasks, sessions) + plan["blocks"],
        "busy":       busy,
        "study_hours": [sched_settings["study_start"], sched_settings["study_end"]],
        "shortfalls": plan["shortfalls"],
        "vacations":  vacations,
    }


@app.get("/plan/limits")
def get_limits(user_id: str = Depends(get_current_user)):
    premium = _is_premium(user_id)
    return {
        "premium":         premium,
        "max_classes":     _max_classes(user_id),
        "current_classes": db.get_class_count(user_id),
    }


# ── Study sessions ────────────────────────────────────────────────────────────

class SessionSave(BaseModel):
    task_id: int
    date: date
    start: int = Field(ge=0, lt=24 * 60)
    hours: float = Field(gt=0, le=24)
    done: bool = False
    focus: str = ""
    topics: list[str] = []
    moved_from: date | None = None


class SessionEdit(BaseModel):
    date: Date | None = None
    start: int | None = Field(default=None, ge=0, lt=24 * 60)
    done: bool | None = None
    focus: str | None = None
    topics: list[str] | None = None


class SessionSkip(BaseModel):
    task_id: int
    date: date


def _own_task(task_id: int, user_id: str) -> dict:
    task = db.get_task(task_id, user_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return task


def _own_session(session_id: int, user_id: str) -> dict:
    session = db.get_session(session_id, user_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


def _check_before_due(day: str, done: bool, task: dict):
    if not done and day >= task["due_date"]:
        raise HTTPException(status_code=400, detail=f"Pick a day before it's due ({task['due_date']}).")


@app.post("/sessions")
def save_session(s: SessionSave, user_id: str = Depends(get_current_user)):
    """Turn a planned session into a saved one, by finishing it or moving it."""
    task = _own_task(s.task_id, user_id)
    fields = s.model_dump(mode="json")
    _check_before_due(fields["date"], s.done, task)
    if s.moved_from and s.moved_from != s.date:
        db.set_skip(s.task_id, s.moved_from.isoformat(), True)
    db.set_skip(s.task_id, fields["date"], False)
    return {"id": db.create_session(fields)}


@app.patch("/sessions/{session_id}")
def edit_session(session_id: int, edit: SessionEdit, user_id: str = Depends(get_current_user)):
    old = _own_session(session_id, user_id)
    new = {**old, **edit.model_dump(mode="json", exclude_none=True)}
    _check_before_due(new["date"], new["done"], _own_task(old["task_id"], user_id))
    if new["date"] != old["date"]:
        db.set_skip(old["task_id"], old["date"], True)
        db.set_skip(old["task_id"], new["date"], False)
    db.update_session(session_id, new)
    return {"ok": True}


@app.delete("/sessions/{session_id}")
def reset_session(session_id: int, user_id: str = Depends(get_current_user)):
    """Hand a saved session back to the planner."""
    _own_session(session_id, user_id)
    db.delete_session(session_id)
    return {"ok": True}


@app.post("/sessions/skip")
def skip_day(s: SessionSkip, user_id: str = Depends(get_current_user)):
    """Not that day: drop the task's unfinished sessions there and plan them elsewhere."""
    _own_task(s.task_id, user_id)
    day = s.date.isoformat()
    for x in db.get_sessions(user_id):
        if x["task_id"] == s.task_id and x["date"] == day and not x["done"]:
            db.delete_session(x["id"])
    db.set_skip(s.task_id, day, True)
    return {"ok": True}


# ── Busy times ────────────────────────────────────────────────────────────────

class BusyCreate(BaseModel):
    label: str = ""
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(min_length=1)
    start: int = Field(ge=0, lt=24 * 60)
    end: int = Field(gt=0, le=24 * 60)


@app.post("/busy")
def create_busy(b: BusyCreate, user_id: str = Depends(get_current_user)):
    if b.start == b.end:
        raise HTTPException(status_code=400, detail="Start and end times can't match.")
    return {"id": db.add_busy(b.label, sorted(set(b.days)), b.start, b.end, user_id)}


@app.delete("/busy/{busy_id}")
def remove_busy(busy_id: int, user_id: str = Depends(get_current_user)):
    db.delete_busy(busy_id, user_id)
    return {"ok": True}


# ── Vacations ─────────────────────────────────────────────────────────────────

class VacationCreate(BaseModel):
    label: str = ""
    start_date: date
    end_date: date


@app.get("/vacations")
def list_vacations(user_id: str = Depends(get_current_user)):
    return db.get_vacations(user_id)


@app.post("/vacations")
def create_vacation(v: VacationCreate, user_id: str = Depends(get_current_user)):
    vid = db.add_vacation(v.label, v.start_date, v.end_date, user_id)
    return {"id": vid, **v.model_dump()}


@app.delete("/vacations/{vacation_id}")
def remove_vacation(vacation_id: int, user_id: str = Depends(get_current_user)):
    db.delete_vacation(vacation_id, user_id)
    return {"ok": True}


# ── Scheduler Settings ────────────────────────────────────────────────────────

@app.get("/settings/scheduler")
def get_scheduler_settings(user_id: str = Depends(get_current_user)):
    return db.get_scheduler_settings(user_id)


@app.post("/settings/scheduler")
def update_scheduler_settings(updates: dict[str, float], user_id: str = Depends(get_current_user)):
    db.set_scheduler_settings(updates, user_id)
    return db.get_scheduler_settings(user_id)


# ── Upgrade / Stripe ──────────────────────────────────────────────────────────

@app.post("/upgrade/checkout")
def create_checkout(user_id: str = Depends(get_current_user)):
    if not stripe.api_key:
        raise HTTPException(status_code=500, detail="Stripe is not configured.")
    if not STRIPE_PRICE_ID:
        raise HTTPException(status_code=500, detail="Stripe price ID is not configured.")
    session = stripe.checkout.Session.create(
        mode="subscription",
        payment_method_types=["card"],
        line_items=[{"price": STRIPE_PRICE_ID, "quantity": 1}],
        success_url=f"{FRONTEND_URL}?upgraded=1",
        cancel_url=f"{FRONTEND_URL}?upgraded=0",
        client_reference_id=user_id,
        metadata={"user_id": user_id},
    )
    return {"url": session.url}


@app.post("/upgrade/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    # Read the verified payload as plain dicts; newer Stripe objects have no .get()
    event = json.loads(payload)
    event_type = event["type"]
    obj = event["data"]["object"]

    if event_type == "checkout.session.completed":
        user_id = obj.get("client_reference_id") or obj.get("metadata", {}).get("user_id", "")
        customer_id = obj.get("customer", "")
        if user_id and customer_id:
            db.set_setting("user_id", user_id, user_id=f"stripe:{customer_id}")
            # The subscription event can arrive before this one, when we don't
            # yet know whose it is, so a paid checkout unlocks premium itself
            if obj.get("payment_status") in ("paid", "no_payment_required"):
                db.set_setting("premium", "true", user_id=user_id)

    elif event_type in ("customer.subscription.created", "customer.subscription.updated"):
        if obj.get("status") == "active":
            customer_id = obj.get("customer", "")
            user_id = db.get_setting("user_id", user_id=f"stripe:{customer_id}")
            if user_id:
                db.set_setting("premium", "true", user_id=user_id)

    elif event_type == "customer.subscription.deleted":
        customer_id = obj.get("customer", "")
        user_id = db.get_setting("user_id", user_id=f"stripe:{customer_id}")
        if user_id:
            db.set_setting("premium", "false", user_id=user_id)

    return {"ok": True}


# ── Helpers ───────────────────────────────────────────────────────────────────

_CLASS_COLORS = [
    "#6366f1", "#ec4899", "#f59e0b", "#10b981",
    "#3b82f6", "#8b5cf6", "#ef4444", "#14b8a6",
]


def _next_color(user_id: str) -> str:
    count = db.get_class_count(user_id)
    return _CLASS_COLORS[count % len(_CLASS_COLORS)]
