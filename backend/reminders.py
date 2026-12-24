"""The daily email: what to study today, and what's due tomorrow."""
import logging
import os
from datetime import date, timedelta
from html import escape

import httpx

log = logging.getLogger(__name__)


def configured() -> bool:
    return all(os.getenv(k) for k in ("RESEND_API_KEY", "REMINDER_FROM", "API_URL", "FRONTEND_URL"))


def _time(mins: int) -> str:
    h, m = divmod(mins, 60)
    return f"{(h + 11) % 12 + 1}{f':{m:02d}' if m else ''} {'AM' if h < 12 else 'PM'}"


def _length(hours: float) -> str:
    h, m = divmod(round(hours * 60), 60)
    return " ".join(x for x in (f"{h}h" if h else "", f"{m}m" if m else "") if x)


def compose(plan: dict, today: date) -> dict | None:
    """Subject and body for the day, or None when there's nothing to say."""
    tomorrow = (today + timedelta(days=1)).isoformat()
    sessions = [b for b in plan["blocks"] if b["date"] == today.isoformat() and not b["done"]]
    due = [t for t in plan["tasks"] if t["due_date"] == tomorrow and not t["hidden"]]
    if not sessions and not due:
        return None

    study = [(f"{_time(b['start'])}: {b['focus'] or b['task_title']}",
              f"{_length(b['hours'])}, {b['task_title']}, {b['class_name']}" if b["focus"]
              else f"{_length(b['hours'])}, {b['class_name']}") for b in sessions]
    tasks = [(t["title"], t["class_name"]) for t in due]
    subject = f"Today at {study[0][0]}" if study else f"Due tomorrow: {tasks[0][0]}"
    if len(study) > 1:
        subject += f", and {len(study) - 1} more"
    return {"subject": subject[:150], "sections": [
        s for s in (("Today's sessions", study), ("Due tomorrow", tasks)) if s[1]]}


def _render(sections: list, unsubscribe: str) -> tuple[str, str]:
    app = os.environ["FRONTEND_URL"]
    text, html = [], []
    for heading, items in sections:
        text += [heading, *(f"- {a} ({b})" for a, b in items), ""]
        html.append(f'<h2 style="font-size:18px;margin:24px 0 8px">{heading}</h2>')
        html += [f'<p style="margin:0 0 12px"><strong>{escape(a)}</strong><br>'
                 f'<span style="color:#55525e">{escape(b)}</span></p>' for a, b in items]
    text += [f"Open Syllabuddy: {app}", "Can't make a session? Move it there and your week will adjust.",
             "", f"Stop these emails: {unsubscribe}"]
    body = (
        '<div style="font:16px/1.5 system-ui,sans-serif;color:#16151a;max-width:480px;margin:0 auto;padding:16px">'
        + "".join(html)
        + f'<p style="margin:24px 0"><a href="{escape(app)}" style="background:#16151a;color:#fff;padding:12px 18px;'
          'border-radius:4px;text-decoration:none;font-weight:700">Open Syllabuddy</a></p>'
          "<p>Can't make a session? Move it there and your week will adjust.</p>"
        + f'<p style="font-size:14px;color:#55525e"><a href="{escape(unsubscribe)}" style="color:#55525e">'
          "Stop these emails</a></p></div>"
    )
    return "\n".join(text), body


def send(reminder: dict, message: dict, today: date):
    unsubscribe = f"{os.environ['API_URL'].rstrip('/')}/unsubscribe/{reminder['unsubscribe_token']}"
    text, html = _render(message["sections"], unsubscribe)
    r = httpx.post(
        "https://api.resend.com/emails", timeout=15,
        headers={
            "Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
            "Idempotency-Key": f"daily/{reminder['unsubscribe_token']}/{today.isoformat()}",
        },
        json={
            "from": os.environ["REMINDER_FROM"], "to": [reminder["email"]],
            "subject": message["subject"], "text": text, "html": html,
            "headers": {"List-Unsubscribe": f"<{unsubscribe}>",
                        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
        },
    )
    r.raise_for_status()


def run(db, build_plan) -> dict:
    """Email everyone whose reminder time has come. Safe to call as often as you like."""
    counts = {"sent": 0, "nothing_today": 0, "failed": 0}
    for reminder in db.claim_due_reminders():
        today = date.fromisoformat(reminder["last_sent"])
        try:
            message = compose(build_plan(reminder["user_id"], today, reminder["hour"] * 60), today)
            if message:
                send(reminder, message, today)
            counts["sent" if message else "nothing_today"] += 1
        except Exception:
            log.exception("Reminder failed")
            db.release_reminder(reminder["user_id"])  # try again on the next run
            counts["failed"] += 1
    return counts
