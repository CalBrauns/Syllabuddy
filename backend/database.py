import json
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", str(Path(__file__).parent / "study.db")))


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS classes (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT '',
                name    TEXT NOT NULL,
                color   TEXT NOT NULL DEFAULT '#6366f1'
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                class_id        INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
                title           TEXT NOT NULL,
                type            TEXT NOT NULL,
                due_date        TEXT NOT NULL,
                description     TEXT DEFAULT '',
                estimated_hours REAL NOT NULL DEFAULT 1.0,
                hidden          INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS vacations (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    TEXT NOT NULL DEFAULT '',
                label      TEXT NOT NULL DEFAULT '',
                start_date TEXT NOT NULL,
                end_date   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS study_sessions (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                date    TEXT NOT NULL,
                start   INTEGER NOT NULL,
                hours   REAL NOT NULL,
                done    INTEGER NOT NULL DEFAULT 0,
                focus   TEXT NOT NULL DEFAULT '',
                topics  TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS session_skips (
                task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                date    TEXT NOT NULL,
                PRIMARY KEY (task_id, date)
            );
            CREATE TABLE IF NOT EXISTS busy_times (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                label   TEXT NOT NULL DEFAULT '',
                days    TEXT NOT NULL,
                start   INTEGER NOT NULL,
                end     INTEGER NOT NULL
            );
        """)
        # Additive migrations for existing tables
        existing = {
            table: [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            for table in ("classes", "tasks", "vacations")
        }
        if "hidden" not in existing["tasks"]:
            conn.execute("ALTER TABLE tasks ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
        if "topics" not in existing["tasks"]:
            conn.execute("ALTER TABLE tasks ADD COLUMN topics TEXT NOT NULL DEFAULT '[]'")
        if "user_id" not in existing["classes"]:
            conn.execute("ALTER TABLE classes ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")
        if "user_id" not in existing["vacations"]:
            conn.execute("ALTER TABLE vacations ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")


# ── Classes ──────────────────────────────────────────────────────────────────

def get_classes(user_id: str):
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT c.id, c.name, c.color, COUNT(t.id) as task_count
            FROM classes c LEFT JOIN tasks t ON t.class_id = c.id
            WHERE c.user_id = ?
            GROUP BY c.id
        """, (user_id,)).fetchall()
    return [dict(r) for r in rows]


def get_class_count(user_id: str):
    with get_conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM classes WHERE user_id = ?", (user_id,)
        ).fetchone()[0]


def create_class(name: str, color: str, user_id: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO classes (name, color, user_id) VALUES (?, ?, ?)",
            (name, color, user_id),
        )
        return cur.lastrowid


def delete_class(class_id: int, user_id: str):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM classes WHERE id = ? AND user_id = ?", (class_id, user_id)
        )


# ── Tasks ─────────────────────────────────────────────────────────────────────

def _task_params(task: dict) -> dict:
    return {**task, "topics": json.dumps(task.get("topics") or [])}


def _task(row) -> dict:
    return {**dict(row), "topics": json.loads(row["topics"])}


def owns_class(class_id: int, user_id: str) -> bool:
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM classes WHERE id = ? AND user_id = ?", (class_id, user_id)
        ).fetchone() is not None


def create_task(task: dict) -> int:
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO tasks (class_id, title, type, due_date, description, estimated_hours, topics)
            VALUES (:class_id, :title, :type, :due_date, :description, :estimated_hours, :topics)
        """, _task_params(task))
        return cur.lastrowid


def insert_tasks(tasks: list[dict]):
    with get_conn() as conn:
        conn.executemany("""
            INSERT INTO tasks (class_id, title, type, due_date, description, estimated_hours, topics)
            VALUES (:class_id, :title, :type, :due_date, :description, :estimated_hours, :topics)
        """, [_task_params(t) for t in tasks])


def get_tasks(user_id: str, class_id: int | None = None, include_hidden: bool = False):
    with get_conn() as conn:
        hidden_filter = "" if include_hidden else "AND t.hidden = 0"
        if class_id:
            rows = conn.execute(
                f"SELECT t.*, c.color FROM tasks t JOIN classes c ON c.id = t.class_id WHERE t.class_id = ? AND c.user_id = ? {hidden_filter}",
                (class_id, user_id),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT t.*, c.color FROM tasks t JOIN classes c ON c.id = t.class_id WHERE c.user_id = ? {hidden_filter} ORDER BY t.due_date",
                (user_id,),
            ).fetchall()
    return [_task(r) for r in rows]


def get_tasks_for_sidebar(class_id: int, user_id: str):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT t.*, c.color FROM tasks t JOIN classes c ON c.id = t.class_id WHERE t.class_id = ? AND c.user_id = ? ORDER BY t.due_date",
            (class_id, user_id),
        ).fetchall()
    return [_task(r) for r in rows]


def toggle_task_hidden(task_id: int, user_id: str) -> bool:
    with get_conn() as conn:
        owns = conn.execute(
            "SELECT 1 FROM tasks t JOIN classes c ON c.id = t.class_id WHERE t.id = ? AND c.user_id = ?",
            (task_id, user_id),
        ).fetchone()
        if not owns:
            return False
        conn.execute("UPDATE tasks SET hidden = 1 - hidden WHERE id = ?", (task_id,))
        row = conn.execute("SELECT hidden FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return bool(row["hidden"])


def get_task(task_id: int, user_id: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT t.*, c.name as class_name, c.color FROM tasks t JOIN classes c ON c.id = t.class_id WHERE t.id = ? AND c.user_id = ?",
            (task_id, user_id),
        ).fetchone()
    return _task(row) if row else None


def delete_task(task_id: int, user_id: str):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM tasks WHERE id = ? AND id IN (SELECT t.id FROM tasks t JOIN classes c ON c.id = t.class_id WHERE c.user_id = ?)",
            (task_id, user_id),
        )


def update_task(task_id: int, fields: dict, user_id: str):
    allowed = {"title", "type", "due_date", "description", "estimated_hours", "topics"}
    updates = {k: json.dumps(v) if k == "topics" else v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE tasks SET {set_clause} WHERE id = ? AND id IN (SELECT t.id FROM tasks t JOIN classes c ON c.id = t.class_id WHERE c.user_id = ?)",
            (*updates.values(), task_id, user_id),
        )


# ── Settings ──────────────────────────────────────────────────────────────────

def get_setting(key: str, user_id: str = "", default: str = "") -> str:
    full_key = f"{user_id}:{key}" if user_id else key
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (full_key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str, user_id: str = ""):
    full_key = f"{user_id}:{key}" if user_id else key
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (full_key, value)
        )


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
    prefix = f"{user_id}:sched_"
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT key, value FROM settings WHERE key LIKE ?", (prefix + "%",)
        ).fetchall()
    stored = {r["key"][len(prefix):]: r["value"] for r in rows}
    return {
        k: float(stored[k]) if k in stored else default
        for k, default in SCHEDULER_DEFAULTS.items()
    }


def set_scheduler_settings(updates: dict, user_id: str):
    prefix = f"{user_id}:sched_"
    with get_conn() as conn:
        for k, v in updates.items():
            if k in SCHEDULER_DEFAULTS:
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (prefix + k, str(v)),
                )


# ── Study sessions the student finished or moved ─────────────────────────────

def _session(row) -> dict:
    return {**dict(row), "done": bool(row["done"]), "topics": json.loads(row["topics"])}


_OWNED_SESSIONS = """
    SELECT s.* FROM study_sessions s
    JOIN tasks t ON t.id = s.task_id JOIN classes c ON c.id = t.class_id
    WHERE c.user_id = ?
"""


def get_sessions(user_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(f"{_OWNED_SESSIONS} ORDER BY s.date, s.start", (user_id,)).fetchall()
    return [_session(r) for r in rows]


def get_session(session_id: int, user_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(f"{_OWNED_SESSIONS} AND s.id = ?", (user_id, session_id)).fetchone()
    return _session(row) if row else None


def create_session(s: dict) -> int:
    with get_conn() as conn:
        return conn.execute("""
            INSERT INTO study_sessions (task_id, date, start, hours, done, focus, topics)
            VALUES (:task_id, :date, :start, :hours, :done, :focus, :topics)
        """, {**s, "topics": json.dumps(s["topics"])}).lastrowid


def update_session(session_id: int, s: dict):
    with get_conn() as conn:
        conn.execute("""
            UPDATE study_sessions SET date = :date, start = :start, done = :done,
                focus = :focus, topics = :topics WHERE id = :id
        """, {**s, "topics": json.dumps(s["topics"]), "id": session_id})


def delete_session(session_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM study_sessions WHERE id = ?", (session_id,))


def get_skips(user_id: str) -> set[tuple[int, str]]:
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT k.task_id, k.date FROM session_skips k
            JOIN tasks t ON t.id = k.task_id JOIN classes c ON c.id = t.class_id
            WHERE c.user_id = ?
        """, (user_id,)).fetchall()
    return {(r["task_id"], r["date"]) for r in rows}


def set_skip(task_id: int, day: str, skip: bool):
    sql = ("INSERT OR IGNORE INTO session_skips (task_id, date) VALUES (?, ?)" if skip
           else "DELETE FROM session_skips WHERE task_id = ? AND date = ?")
    with get_conn() as conn:
        conn.execute(sql, (task_id, day))


# ── Busy times (weekly) ──────────────────────────────────────────────────────

def get_busy(user_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, label, days, start, end FROM busy_times WHERE user_id = ? ORDER BY start",
            (user_id,),
        ).fetchall()
    return [{**dict(r), "days": json.loads(r["days"])} for r in rows]


def add_busy(label: str, days: list[int], start: int, end: int, user_id: str) -> int:
    with get_conn() as conn:
        return conn.execute(
            "INSERT INTO busy_times (user_id, label, days, start, end) VALUES (?, ?, ?, ?, ?)",
            (user_id, label, json.dumps(days), start, end),
        ).lastrowid


def delete_busy(busy_id: int, user_id: str):
    with get_conn() as conn:
        conn.execute("DELETE FROM busy_times WHERE id = ? AND user_id = ?", (busy_id, user_id))


# ── Vacations ─────────────────────────────────────────────────────────────────

def get_vacations(user_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM vacations WHERE user_id = ? ORDER BY start_date", (user_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def add_vacation(label: str, start_date: str, end_date: str, user_id: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO vacations (label, start_date, end_date, user_id) VALUES (?, ?, ?, ?)",
            (label, start_date, end_date, user_id),
        )
        return cur.lastrowid


def delete_vacation(vacation_id: int, user_id: str):
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM vacations WHERE id = ? AND user_id = ?", (vacation_id, user_id)
        )
