import localenv  # noqa: F401  (must come first)
import json
import logging
import os
from datetime import date, timedelta
from hmac import compare_digest
from typing import Annotated, Literal
from uuid import UUID
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import AfterValidator, BaseModel, Field
import anthropic
import httpx
import stripe

import database as db
import parser as syllabus_parser
import scheduler
import clerk
import reminders
from auth import ALLOWED_ORIGINS, DEV_MODE, get_current_user
from limits import BodyLimit
from models import TaskType

# Generous for a real student, small enough that nobody can fill the database or
# hand the planner centuries of days to work through
MAX_CLASSES = 30
MAX_TASKS_PER_CLASS = 300
MAX_BUSY = MAX_VACATIONS = 60


def _sensible(d: date) -> date:
    if not date(2000, 1, 1) <= d <= date.today() + timedelta(days=3 * 366):
        raise ValueError("Pick a date within the next three years.")
    return d


Date = Annotated[date, AfterValidator(_sensible)]
Title = Annotated[str, Field(min_length=1, max_length=syllabus_parser.MAX_TITLE)]
Label = Annotated[str, Field(max_length=100)]
Text = Annotated[str, Field(max_length=syllabus_parser.MAX_TEXT)]
Topics = Annotated[list[Annotated[str, Field(max_length=syllabus_parser.MAX_TITLE)]],
                   Field(max_length=syllabus_parser.MAX_TOPICS)]

stripe.api_key        = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRICE_ID       = os.getenv("STRIPE_PRICE_ID", "")
FRONTEND_URL          = os.getenv("FRONTEND_URL", "http://localhost:5173")

log = logging.getLogger(__name__)

# The list of endpoints is only published when testing locally
app = FastAPI(title="Syllabuddy API", openapi_url="/openapi.json" if DEV_MODE else None)

app.add_middleware(BodyLimit)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_premium(user_id: str) -> bool:
    return db.get_setting("premium", user_id=user_id) == "true"

def _in_beta() -> bool:
    """Set BETA_MODE=true while testing: everyone gets every feature, and nobody is charged."""
    return os.getenv("BETA_MODE", "").strip().lower() in ("true", "1", "yes")


def _max_classes(user_id: str) -> int:
    return MAX_CLASSES if _in_beta() or _is_premium(user_id) else 1


# ── Classes ──────────────────────────────────────────────────────────────────

@app.get("/classes")
def list_classes(user_id: str = Depends(get_current_user)):
    return db.get_classes(user_id)


@app.delete("/classes/{class_id}")
def remove_class(class_id: int, user_id: str = Depends(get_current_user)):
    db.delete_class(class_id, user_id)
    return {"ok": True}


# ── Color theme ──────────────────────────────────────────────────────────────

THEMES = Literal["black", "blue", "green", "lavender"]  # colors are in frontend/src/themes.js


class ThemeSave(BaseModel):
    theme: THEMES


@app.put("/settings/theme")
def save_theme(body: ThemeSave, user_id: str = Depends(get_current_user)):
    db.set_setting("theme", body.theme, user_id=user_id)
    return body


# ── Upload + Parse ───────────────────────────────────────────────────────────

MAX_FILE_BYTES = 10 * 1024 * 1024
UPLOADS_PER_DAY = 10
# Caps the Claude bill even if someone signs up with hundreds of accounts
ALL_UPLOADS_PER_DAY = int(os.getenv("ALL_UPLOADS_PER_DAY", "200"))


def _check_class_limit(user_id: str):
    if db.get_class_count(user_id) >= _max_classes(user_id):
        if _in_beta() or _is_premium(user_id):
            raise HTTPException(status_code=403, detail=f"You can have up to {MAX_CLASSES} classes. Delete an old one first.")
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
    name = file.filename or ""
    if not name.lower().endswith(syllabus_parser.FILE_TYPES):
        raise HTTPException(status_code=400, detail="Upload a PDF, Word file (.docx) or photo.")
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="That file is over 10 MB.")

    # Each upload costs an AI call, and drafts don't count toward the class limit
    if not db.count_today("uploads", user_id, UPLOADS_PER_DAY):
        raise HTTPException(status_code=429, detail="That's a lot of uploads for one day. Try again tomorrow.")
    if not db.count_today("uploads", "everyone", ALL_UPLOADS_PER_DAY):
        log.error("Daily limit of %s uploads reached for all users", ALL_UPLOADS_PER_DAY)
        raise HTTPException(status_code=503, detail="Syllabuddy has read all the syllabi it can today. Try again tomorrow.")

    try:
        return syllabus_parser.parse_syllabus(name, data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except anthropic.APIError:
        log.exception("Syllabus reader failed")
        raise HTTPException(status_code=503, detail="The syllabus reader is busy. Try again in a minute.")


class ImportTask(BaseModel):
    title: Title
    type: TaskType
    due_date: Date | None = None  # some syllabi announce dates later
    description: Text = ""
    estimated_hours: float = Field(gt=0, le=100)
    topics: Topics = []


class ClassImport(BaseModel):
    class_name: Title
    tasks: list[ImportTask] = Field(max_length=MAX_TASKS_PER_CLASS)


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
    title: Title | None = None
    type: TaskType | None = None
    due_date: Date | None = None
    description: Text | None = None
    estimated_hours: float | None = Field(default=None, gt=0, le=100)
    topics: Topics | None = None


@app.post("/tasks")
def add_task(task: TaskCreate, user_id: str = Depends(get_current_user)):
    if not db.owns_class(task.class_id, user_id):
        raise HTTPException(status_code=404, detail="Class not found.")
    if len(db.get_tasks(user_id, task.class_id, include_hidden=True)) >= MAX_TASKS_PER_CLASS:
        raise HTTPException(status_code=400, detail=f"A class can have up to {MAX_TASKS_PER_CLASS} tasks.")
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

def _build_plan(user_id: str, today: date, now: int) -> dict:
    everything = db.get_tasks(user_id, include_hidden=True)
    tasks = [t for t in everything if t["due_date"]]
    settings = db.get_scheduler_settings(user_id)
    sessions = db.get_sessions(user_id)
    vacations = db.get_vacations(user_id)
    busy = db.get_busy(user_id)
    plan = scheduler.generate_study_plan(
        [t for t in tasks if not t["hidden"]], today=today, vacations=vacations,
        settings=settings, sessions=sessions,
        busy=busy, skips=db.get_skips(user_id), now=now,
    )
    return {
        "tasks":       tasks,
        "undated":     [t for t in everything if not t["due_date"]],
        "blocks":      scheduler.finished_blocks(tasks, sessions) + plan["blocks"],
        "busy":        busy,
        "study_hours": [settings["study_start"], settings["study_end"]],
        "shortfalls":  plan["shortfalls"],
        "vacations":   vacations,
    }


@app.get("/plan")
def get_plan(
    today: date | None = None,
    now: int = 0,
    user_id: str = Depends(get_current_user),
):
    # The browser sends its own date: a UTC server is already on tomorrow by
    # evening in the US. Ignore anything that no time zone could explain.
    server_today = date.today()
    if today is None or abs((today - server_today).days) > 1:
        today = server_today
    return _build_plan(user_id, today, now)


@app.get("/plan/limits")
def get_limits(user_id: str = Depends(get_current_user)):
    premium = _is_premium(user_id)
    return {
        "premium":         premium,
        "beta":            _in_beta(),
        "max_classes":     _max_classes(user_id),
        "current_classes": db.get_class_count(user_id),
        "theme":           db.get_setting("theme", user_id=user_id) or None,
    }


# ── Study sessions ────────────────────────────────────────────────────────────

class SessionSave(BaseModel):
    task_id: int
    date: Date
    start: int = Field(ge=0, lt=24 * 60)
    hours: float = Field(gt=0, le=24)
    done: bool = False
    focus: Text = ""
    topics: Topics = []
    moved_from: Date | None = None


class SessionEdit(BaseModel):
    date: Date | None = None
    start: int | None = Field(default=None, ge=0, lt=24 * 60)
    done: bool | None = None
    focus: Text | None = None
    topics: Topics | None = None


class SessionSkip(BaseModel):
    task_id: int
    date: Date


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
    if not task["due_date"]:
        raise HTTPException(status_code=400, detail="Add a due date to this first.")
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
    label: Label = ""
    days: list[Annotated[int, Field(ge=0, le=6)]] = Field(min_length=1, max_length=7)
    start: int = Field(ge=0, lt=24 * 60)
    end: int = Field(gt=0, le=24 * 60)


@app.post("/busy")
def create_busy(b: BusyCreate, user_id: str = Depends(get_current_user)):
    if b.start == b.end:
        raise HTTPException(status_code=400, detail="Start and end times can't match.")
    if len(db.get_busy(user_id)) >= MAX_BUSY:
        raise HTTPException(status_code=400, detail="That's too many busy times. Remove one first.")
    return {"id": db.add_busy(b.label, sorted(set(b.days)), b.start, b.end, user_id)}


@app.delete("/busy/{busy_id}")
def remove_busy(busy_id: int, user_id: str = Depends(get_current_user)):
    db.delete_busy(busy_id, user_id)
    return {"ok": True}


# ── Vacations ─────────────────────────────────────────────────────────────────

class VacationCreate(BaseModel):
    label: Label = ""
    start_date: Date
    end_date: Date


@app.get("/vacations")
def list_vacations(user_id: str = Depends(get_current_user)):
    return db.get_vacations(user_id)


@app.post("/vacations")
def create_vacation(v: VacationCreate, user_id: str = Depends(get_current_user)):
    if len(db.get_vacations(user_id)) >= MAX_VACATIONS:
        raise HTTPException(status_code=400, detail="That's a lot of time off. Remove one first.")
    vid = db.add_vacation(v.label, v.start_date, v.end_date, user_id)
    return {"id": vid, **v.model_dump()}


@app.delete("/vacations/{vacation_id}")
def remove_vacation(vacation_id: int, user_id: str = Depends(get_current_user)):
    db.delete_vacation(vacation_id, user_id)
    return {"ok": True}


# ── Scheduler Settings ────────────────────────────────────────────────────────

Spread = Annotated[int, Field(ge=1, le=60)]
Minute = Annotated[int, Field(ge=0, le=24 * 60)]


class SchedulerSave(BaseModel):
    daily_cap: float | None = Field(default=None, gt=0, le=24)
    spread_exam: Spread | None = None
    spread_project: Spread | None = None
    spread_assignment: Spread | None = None
    spread_quiz: Spread | None = None
    spread_reading: Spread | None = None
    spread_other: Spread | None = None
    study_start: Minute | None = None
    study_end: Minute | None = None
    preferred_start: Minute | None = None


@app.get("/settings/scheduler")
def get_scheduler_settings(user_id: str = Depends(get_current_user)):
    return db.get_scheduler_settings(user_id)


@app.post("/settings/scheduler")
def update_scheduler_settings(updates: SchedulerSave, user_id: str = Depends(get_current_user)):
    db.set_scheduler_settings(updates.model_dump(exclude_none=True), user_id)
    return db.get_scheduler_settings(user_id)


# ── Feedback ──────────────────────────────────────────────────────────────────

FEEDBACK_PER_DAY = 20


class FeedbackSend(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    screen: str = Field(default="", max_length=100)


@app.post("/feedback")
def send_feedback(body: FeedbackSend, user_id: str = Depends(get_current_user)):
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Write something first.")
    if not db.add_feedback(user_id, message, body.screen, FEEDBACK_PER_DAY):
        raise HTTPException(status_code=429, detail="That's a lot of feedback for one day. Thank you! Send more tomorrow.")
    return {"ok": True}


# ── Email reminders ──────────────────────────────────────────────────────────

class ReminderSave(BaseModel):
    timezone: str
    hour: int = Field(ge=0, le=23)


@app.get("/reminders")
def get_reminders(user_id: str = Depends(get_current_user)):
    r = db.get_reminder(user_id)
    return {
        "available": reminders.configured() and clerk.configured(),
        "on": r is not None,
        "hour": r["hour"] if r else 8,
        "email": r["email"] if r else None,
    }


@app.put("/reminders")
def turn_on_reminders(body: ReminderSave, user_id: str = Depends(get_current_user)):
    if not (reminders.configured() and clerk.configured()):
        raise HTTPException(status_code=503, detail="Email reminders aren't set up yet.")
    if not db.is_timezone(body.timezone):
        raise HTTPException(status_code=400, detail="That time zone isn't recognized.")
    # Ask Clerk for the address, so nobody can point these emails at someone else
    try:
        email = clerk.verified_email(user_id)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Your email couldn't be looked up. Try again in a minute.")
    if not email:
        raise HTTPException(status_code=400, detail="Verify your email address in your account first.")
    db.save_reminder(user_id, email, body.timezone, body.hour)
    return get_reminders(user_id)


@app.delete("/reminders")
def turn_off_reminders(user_id: str = Depends(get_current_user)):
    db.delete_reminder(user_id)
    return get_reminders(user_id)


@app.post("/reminders/run")
def run_reminders(request: Request):
    """Called on a schedule, about every 15 minutes, by whatever hosts the backend."""
    secret = os.getenv("CRON_SECRET", "")
    given = request.headers.get("authorization", "")
    if not secret or not compare_digest(given.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(status_code=401, detail="Not allowed.")
    if not reminders.configured():
        raise HTTPException(status_code=503, detail="Email reminders aren't set up yet.")
    return reminders.run(db, _build_plan)


def _page(body: str) -> HTMLResponse:
    return HTMLResponse(
        '<!DOCTYPE html><html lang="en"><meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Syllabuddy emails</title>"
        f'<body style="font:18px/1.5 system-ui,sans-serif;max-width:28rem;margin:15vh auto;padding:0 20px">{body}')


# Opening the link only asks, because email scanners open links on their own.
# The unsubscribe button built into email apps sends the POST directly.
@app.get("/unsubscribe/{token}")
def unsubscribe_page(token: UUID):
    return _page('<h1 style="font-size:26px">Stop daily study emails?</h1><form method="post">'
                 '<button style="font:inherit;font-weight:700;padding:10px 18px">Stop emails</button></form>')


@app.post("/unsubscribe/{token}")
def unsubscribe(token: UUID):
    db.unsubscribe(str(token))
    return _page('<h1 style="font-size:26px">You won\'t get daily study emails anymore.</h1>'
                 "<p>You can turn them back on in Syllabuddy, under Account.</p>")


# ── Account ───────────────────────────────────────────────────────────────────

@app.get("/account/export")
def export_account(user_id: str = Depends(get_current_user)):
    reminder = db.get_reminder(user_id)
    return {
        "classes":   db.get_classes(user_id),
        "tasks":     db.get_tasks(user_id, include_hidden=True),
        "sessions":  db.get_sessions(user_id),
        "busy":      db.get_busy(user_id),
        "time_off":  db.get_vacations(user_id),
        "settings":  db.get_scheduler_settings(user_id),
        "premium":   _is_premium(user_id),
        "feedback":  db.get_feedback(user_id),
        "reminders": reminder and {k: reminder[k] for k in ("email", "timezone", "hour")},
    }


@app.delete("/account")
def delete_account(user_id: str = Depends(get_current_user)):
    """Stop billing first, then delete the data, then the login. Safe to retry."""
    customers = db.stripe_customers(user_id)
    if not clerk.configured() or (customers and not stripe.api_key):
        raise HTTPException(status_code=503, detail="Accounts can't be deleted here yet. Email us and we'll do it.")
    try:
        for customer in customers:
            try:
                stripe.Customer.delete(customer)  # also cancels their subscription
            except stripe.InvalidRequestError as e:
                if e.code != "resource_missing":
                    raise
        db.delete_account(user_id)
        clerk.delete_user(user_id)
    except (stripe.StripeError, httpx.HTTPError):
        log.exception("Account deletion failed")
        raise HTTPException(status_code=502, detail="Your account wasn't fully deleted. Please try again.")
    return {"ok": True}


# ── Upgrade / Stripe ──────────────────────────────────────────────────────────

@app.post("/upgrade/checkout")
def create_checkout(user_id: str = Depends(get_current_user)):
    if _in_beta():
        raise HTTPException(status_code=403, detail="Syllabuddy is free during the beta.")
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
        # Coming back after cancelling? Keep the same Stripe customer
        **({"customer": customers[-1]} if (customers := db.stripe_customers(user_id)) else {}),
    )
    return {"url": session.url}


@app.post("/billing/portal")
def billing_portal(user_id: str = Depends(get_current_user)):
    """Stripe's own page for changing a card or cancelling."""
    customers = db.stripe_customers(user_id)
    if not customers or not stripe.api_key:
        raise HTTPException(status_code=404, detail="There's no subscription on this account.")
    session = stripe.billing_portal.Session.create(customer=customers[-1], return_url=FRONTEND_URL)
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
