import os
from datetime import date
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import stripe

import database as db
import parser as syllabus_parser
import scheduler
from auth import get_current_user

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

db.init_db()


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

@app.post("/upload")
async def upload_syllabus(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user),
):
    if db.get_class_count(user_id) >= _max_classes(user_id):
        raise HTTPException(
            status_code=403,
            detail="Free plan is limited to 1 class. Upgrade to Syllabuddy Premium for unlimited classes.",
        )
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    pdf_bytes = await file.read()
    try:
        parsed = syllabus_parser.parse_syllabus(pdf_bytes)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    class_id = db.create_class(parsed["class_name"], _next_color(user_id), user_id)
    tasks = [
        {
            "class_id":        class_id,
            "title":           t["title"],
            "type":            t["type"],
            "due_date":        t["due_date"],
            "description":     t.get("description", ""),
            "estimated_hours": t.get("estimated_hours", 1.0),
        }
        for t in parsed.get("tasks", [])
    ]
    db.insert_tasks(tasks)
    return {"class_id": class_id, "class_name": parsed["class_name"], "task_count": len(tasks)}


# ── Tasks ─────────────────────────────────────────────────────────────────────

class TaskCreate(BaseModel):
    class_id: int
    title: str
    type: str
    due_date: str
    description: str = ""
    estimated_hours: float = 1.0


@app.post("/tasks")
def add_task(task: TaskCreate, user_id: str = Depends(get_current_user)):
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
    return db.get_tasks_for_sidebar(class_id, user_id)


@app.post("/tasks/{task_id}/toggle")
def toggle_task(task_id: int, user_id: str = Depends(get_current_user)):
    hidden = db.toggle_task_hidden(task_id, user_id)
    return {"id": task_id, "hidden": hidden}


@app.delete("/tasks/{task_id}")
def remove_task(task_id: int, user_id: str = Depends(get_current_user)):
    db.delete_task(task_id, user_id)
    return {"ok": True}


@app.patch("/tasks/{task_id}")
def edit_task(task_id: int, fields: dict, user_id: str = Depends(get_current_user)):
    db.update_task(task_id, fields, user_id)
    return db.get_task(task_id, user_id)


# ── Study plan ────────────────────────────────────────────────────────────────

@app.get("/plan")
def get_plan(
    week_start: str | None = None,
    user_id: str = Depends(get_current_user),
):
    today = date.today()
    if week_start:
        monday = date.fromisoformat(week_start)
    else:
        monday = today - __import__("datetime").timedelta(days=today.weekday())

    all_tasks = db.get_tasks(user_id, include_hidden=True)
    class_map = {c["id"]: c["name"] for c in db.get_classes(user_id)}
    for t in all_tasks:
        t["class_name"] = class_map.get(t["class_id"], "")
    active_tasks = [t for t in all_tasks if not t["hidden"]]
    vacations = db.get_vacations(user_id)
    sched_settings = db.get_scheduler_settings(user_id)
    blocks = scheduler.generate_study_blocks(
        active_tasks, today=today, vacations=vacations, settings=sched_settings
    )

    return {
        "week_start": monday.isoformat(),
        "tasks":      all_tasks,
        "blocks":     blocks,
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


# ── Vacations ─────────────────────────────────────────────────────────────────

class VacationCreate(BaseModel):
    label: str = ""
    start_date: str
    end_date: str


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
def update_scheduler_settings(updates: dict, user_id: str = Depends(get_current_user)):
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
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    event_type = event["type"]
    obj = event["data"]["object"]

    if event_type == "checkout.session.completed":
        user_id = obj.get("client_reference_id") or obj.get("metadata", {}).get("user_id", "")
        customer_id = obj.get("customer", "")
        if user_id and customer_id:
            db.set_setting("user_id", user_id, user_id=f"stripe:{customer_id}")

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
