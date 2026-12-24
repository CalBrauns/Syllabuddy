"""Postgres storage (Supabase). The schema lives in supabase/migrations."""
import os
from datetime import date
from uuid import UUID

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

DATABASE_URL = os.getenv("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. See README.md for where to find it in Supabase.")

pool = ConnectionPool(
    DATABASE_URL,
    min_size=1,
    max_size=int(os.getenv("DB_POOL_SIZE", "5")),
    # Supabase's transaction pooler doesn't support prepared statements
    kwargs={"row_factory": dict_row, "prepare_threshold": None},
    check=ConnectionPool.check_connection,
    open=True,
)


def _plain(row: dict) -> dict:
    """The rest of the app works with ISO date strings."""
    return {k: v.isoformat() if isinstance(v, date) else str(v) if isinstance(v, UUID) else v
            for k, v in row.items()}


def _all(sql: str, params=()) -> list[dict]:
    with pool.connection() as conn:
        return [_plain(r) for r in conn.execute(sql, params).fetchall()]


def _one(sql: str, params=()) -> dict | None:
    with pool.connection() as conn:
        row = conn.execute(sql, params).fetchone()
    return _plain(row) if row else None


def _run(sql: str, params=()):
    with pool.connection() as conn:
        conn.execute(sql, params)


# ── Classes ──────────────────────────────────────────────────────────────────

def get_classes(user_id: str) -> list[dict]:
    return _all("""
        SELECT c.id, c.name, c.color, COUNT(t.id) AS task_count
        FROM classes c LEFT JOIN tasks t ON t.class_id = c.id
        WHERE c.user_id = %s GROUP BY c.id ORDER BY c.id
    """, (user_id,))


def get_class_count(user_id: str) -> int:
    return _one("SELECT COUNT(*) AS n FROM classes WHERE user_id = %s", (user_id,))["n"]


_INSERT_TASK = """
    INSERT INTO tasks (class_id, title, type, due_date, description, estimated_hours, topics)
    VALUES (%(class_id)s, %(title)s, %(type)s, %(due_date)s, %(description)s, %(estimated_hours)s, %(topics)s)
"""


def _task_params(task: dict) -> dict:
    return {**task, "topics": Jsonb(task.get("topics") or [])}


def create_class(name: str, color: str, user_id: str, tasks: list[dict]) -> int:
    """Save a class and its tasks together, or neither."""
    with pool.connection() as conn:
        class_id = conn.execute(
            "INSERT INTO classes (name, color, user_id) VALUES (%s, %s, %s) RETURNING id",
            (name, color, user_id),
        ).fetchone()["id"]
        conn.cursor().executemany(
            _INSERT_TASK, [_task_params({**t, "class_id": class_id}) for t in tasks])
    return class_id


def delete_class(class_id: int, user_id: str):
    _run("DELETE FROM classes WHERE id = %s AND user_id = %s", (class_id, user_id))


def owns_class(class_id: int, user_id: str) -> bool:
    return _one("SELECT 1 AS ok FROM classes WHERE id = %s AND user_id = %s", (class_id, user_id)) is not None


# ── Tasks ─────────────────────────────────────────────────────────────────────

_OWNED_TASKS = """
    SELECT t.*, c.name AS class_name, c.color
    FROM tasks t JOIN classes c ON c.id = t.class_id WHERE c.user_id = %s
"""


def create_task(task: dict) -> int:
    return _one(_INSERT_TASK + " RETURNING id", _task_params(task))["id"]


def get_tasks(user_id: str, class_id: int | None = None, include_hidden: bool = False) -> list[dict]:
    sql, params = _OWNED_TASKS, [user_id]
    if class_id is not None:
        sql += " AND t.class_id = %s"
        params.append(class_id)
    if not include_hidden:
        sql += " AND NOT t.hidden"
    return _all(sql + " ORDER BY t.due_date, t.id", params)


def get_task(task_id: int, user_id: str) -> dict | None:
    return _one(_OWNED_TASKS + " AND t.id = %s", (user_id, task_id))


def toggle_task_hidden(task_id: int, user_id: str) -> bool:
    row = _one("""
        UPDATE tasks t SET hidden = NOT t.hidden FROM classes c
        WHERE c.id = t.class_id AND t.id = %s AND c.user_id = %s RETURNING t.hidden
    """, (task_id, user_id))
    return bool(row and row["hidden"])


def delete_task(task_id: int, user_id: str):
    _run("""
        DELETE FROM tasks t USING classes c
        WHERE c.id = t.class_id AND t.id = %s AND c.user_id = %s
    """, (task_id, user_id))


_EDITABLE = ("title", "type", "due_date", "description", "estimated_hours", "topics")


def update_task(task_id: int, fields: dict, user_id: str):
    updates = {k: Jsonb(v) if k == "topics" else v for k, v in fields.items() if k in _EDITABLE}
    if not updates:
        return
    # Column names come from _EDITABLE, never from the request
    set_clause = ", ".join(f"{k} = %s" for k in updates)
    _run(f"""
        UPDATE tasks t SET {set_clause} FROM classes c
        WHERE c.id = t.class_id AND t.id = %s AND c.user_id = %s
    """, (*updates.values(), task_id, user_id))


# ── Study sessions the student finished or moved ─────────────────────────────

_OWNED_SESSIONS = """
    SELECT s.id, s.task_id, s.date, s.start_min AS start, s.hours, s.done, s.focus, s.topics
    FROM study_sessions s JOIN tasks t ON t.id = s.task_id JOIN classes c ON c.id = t.class_id
    WHERE c.user_id = %s
"""


def get_sessions(user_id: str) -> list[dict]:
    return _all(_OWNED_SESSIONS + " ORDER BY s.date, s.start_min", (user_id,))


def get_session(session_id: int, user_id: str) -> dict | None:
    return _one(_OWNED_SESSIONS + " AND s.id = %s", (user_id, session_id))


def create_session(s: dict) -> int:
    return _one("""
        INSERT INTO study_sessions (task_id, date, start_min, hours, done, focus, topics)
        VALUES (%(task_id)s, %(date)s, %(start)s, %(hours)s, %(done)s, %(focus)s, %(topics)s)
        RETURNING id
    """, {**s, "topics": Jsonb(s["topics"])})["id"]


def update_session(session_id: int, s: dict):
    _run("""
        UPDATE study_sessions SET date = %(date)s, start_min = %(start)s, done = %(done)s,
            focus = %(focus)s, topics = %(topics)s WHERE id = %(id)s
    """, {**s, "topics": Jsonb(s["topics"]), "id": session_id})


def delete_session(session_id: int):
    _run("DELETE FROM study_sessions WHERE id = %s", (session_id,))


def get_skips(user_id: str) -> set[tuple[int, str]]:
    rows = _all("""
        SELECT k.task_id, k.date FROM session_skips k
        JOIN tasks t ON t.id = k.task_id JOIN classes c ON c.id = t.class_id
        WHERE c.user_id = %s
    """, (user_id,))
    return {(r["task_id"], r["date"]) for r in rows}


def set_skip(task_id: int, day: str, skip: bool):
    _run("INSERT INTO session_skips (task_id, date) VALUES (%s, %s) ON CONFLICT DO NOTHING" if skip
         else "DELETE FROM session_skips WHERE task_id = %s AND date = %s", (task_id, day))


# ── Busy times (weekly) ──────────────────────────────────────────────────────

def get_busy(user_id: str) -> list[dict]:
    return _all("""
        SELECT id, label, days, start_min AS start, end_min AS "end"
        FROM busy_times WHERE user_id = %s ORDER BY start_min, id
    """, (user_id,))


def add_busy(label: str, days: list[int], start: int, end: int, user_id: str) -> int:
    return _one("""
        INSERT INTO busy_times (user_id, label, days, start_min, end_min)
        VALUES (%s, %s, %s, %s, %s) RETURNING id
    """, (user_id, label, Jsonb(days), start, end))["id"]


def delete_busy(busy_id: int, user_id: str):
    _run("DELETE FROM busy_times WHERE id = %s AND user_id = %s", (busy_id, user_id))


# ── Email reminders ──────────────────────────────────────────────────────────

def get_reminder(user_id: str) -> dict | None:
    return _one("SELECT * FROM reminders WHERE user_id = %s", (user_id,))


def is_timezone(name: str) -> bool:
    return _one("SELECT 1 AS ok FROM pg_timezone_names WHERE name = %s", (name,)) is not None


def save_reminder(user_id: str, email: str, timezone: str, hour: int):
    _run("""
        INSERT INTO reminders (user_id, email, timezone, hour) VALUES (%s, %s, %s, %s)
        ON CONFLICT (user_id) DO UPDATE
        SET email = excluded.email, timezone = excluded.timezone, hour = excluded.hour
    """, (user_id, email, timezone, hour))


def delete_reminder(user_id: str):
    _run("DELETE FROM reminders WHERE user_id = %s", (user_id,))


def unsubscribe(token: str):
    _run("DELETE FROM reminders WHERE unsubscribe_token = %s", (token,))


def claim_due_reminders() -> list[dict]:
    """Mark today's reminders as sent and return them, so no two runs send the same one."""
    return _all("""
        UPDATE reminders SET last_sent = (now() AT TIME ZONE timezone)::date
        WHERE extract(hour FROM now() AT TIME ZONE timezone) BETWEEN hour AND hour + 2
          AND last_sent IS DISTINCT FROM (now() AT TIME ZONE timezone)::date
        RETURNING *
    """)


def release_reminder(user_id: str):
    _run("UPDATE reminders SET last_sent = NULL WHERE user_id = %s", (user_id,))


# ── Feedback ──────────────────────────────────────────────────────────────────

def add_feedback(user_id: str, message: str, screen: str, daily_limit: int) -> bool:
    """False when this person has already sent the day's limit."""
    return _one("""
        INSERT INTO feedback (user_id, message, screen)
        SELECT %(user)s, %(message)s, %(screen)s
        WHERE (SELECT count(*) FROM feedback
               WHERE user_id = %(user)s AND created_at > now() - interval '1 day') < %(limit)s
        RETURNING id
    """, {"user": user_id, "message": message, "screen": screen, "limit": daily_limit}) is not None


def get_feedback(user_id: str) -> list[dict]:
    return _all("SELECT message, created_at FROM feedback WHERE user_id = %s ORDER BY id", (user_id,))


# ── Whole account ────────────────────────────────────────────────────────────

def stripe_customers(user_id: str) -> list[str]:
    """The webhook files each customer under 'stripe:<customer id>'."""
    rows = _all("SELECT user_id FROM settings WHERE key = 'user_id' AND value = %s", (user_id,))
    return [r["user_id"].removeprefix("stripe:") for r in rows]


def delete_account(user_id: str):
    """Everything we store about someone. Tasks and sessions go with their classes."""
    with pool.connection() as conn:
        for table in ("classes", "busy_times", "vacations", "reminders", "feedback", "settings"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM settings WHERE key = 'user_id' AND value = %s", (user_id,))


# ── Vacations ─────────────────────────────────────────────────────────────────

def get_vacations(user_id: str) -> list[dict]:
    return _all("SELECT * FROM vacations WHERE user_id = %s ORDER BY start_date", (user_id,))


def add_vacation(label: str, start_date: str, end_date: str, user_id: str) -> int:
    return _one("""
        INSERT INTO vacations (label, start_date, end_date, user_id)
        VALUES (%s, %s, %s, %s) RETURNING id
    """, (label, start_date, end_date, user_id))["id"]


def delete_vacation(vacation_id: int, user_id: str):
    _run("DELETE FROM vacations WHERE id = %s AND user_id = %s", (vacation_id, user_id))


# ── Settings ──────────────────────────────────────────────────────────────────

def get_setting(key: str, user_id: str, default: str = "") -> str:
    row = _one("SELECT value FROM settings WHERE user_id = %s AND key = %s", (user_id, key))
    return row["value"] if row else default


def set_setting(key: str, value: str, user_id: str):
    _run("""
        INSERT INTO settings (user_id, key, value) VALUES (%s, %s, %s)
        ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value
    """, (user_id, key, value))


def count_today(key: str, user_id: str, limit: int) -> bool:
    """Count one use of something, or return False if today's limit is reached.
    One statement, so requests sent at the same moment can't slip past."""
    return _one("""
        INSERT INTO settings (user_id, key, value) VALUES (%(user)s, %(key)s, %(today)s || ':1')
        ON CONFLICT (user_id, key) DO UPDATE SET value = %(today)s || ':' ||
            CASE WHEN split_part(settings.value, ':', 1) = %(today)s
                 THEN split_part(settings.value, ':', 2)::int + 1 ELSE 1 END
        WHERE split_part(settings.value, ':', 1) <> %(today)s
           OR split_part(settings.value, ':', 2)::int < %(limit)s
        RETURNING 1 AS ok
    """, {"user": user_id, "key": key, "today": date.today().isoformat(), "limit": limit}) is not None


SCHEDULER_DEFAULTS = {
    "daily_cap":         2.0,
    "spread_exam":       7,
    "spread_project":    14,
    "spread_assignment": 3,
    "spread_quiz":       2,
    "spread_reading":    2,
    "spread_other":      2,
    # Minutes after midnight
    "study_start":       9 * 60,
    "study_end":         22 * 60,
    "preferred_start":   18 * 60,
}


def get_scheduler_settings(user_id: str) -> dict:
    rows = _all("SELECT key, value FROM settings WHERE user_id = %s", (user_id,))
    stored = {r["key"]: r["value"] for r in rows}
    return {k: float(stored.get(f"sched_{k}", default)) for k, default in SCHEDULER_DEFAULTS.items()}


def set_scheduler_settings(updates: dict, user_id: str):
    for k, v in updates.items():
        if k in SCHEDULER_DEFAULTS:
            set_setting(f"sched_{k}", str(v), user_id)
