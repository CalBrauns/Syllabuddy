"""
Syllabus reader.
Hands Claude the pages of a PDF or photo, so it sees tables the way a student
does. Plain text scrambles schedules printed side by side: "EXAM 2" picks up the
next table's week number. Word files and very long PDFs are read as text.
"""
import base64
import io
import json
import logging
import os
import re
import zipfile
from datetime import date

import anthropic
import docx
import pdfplumber

log = logging.getLogger(__name__)
client = anthropic.Anthropic()

MODEL = os.getenv("SYLLABUS_MODEL", "claude-sonnet-5-6")
MAX_CHARS = 150_000
MAX_PAGES_TO_SEE = 30
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED_BYTES = 60 * 1024 * 1024
MAX_TITLE, MAX_TEXT, MAX_TOPICS, MAX_ITEMS = 200, 2000, 60, 300  # longest the app will save
MIN_CHARS = 500  # less than this and a long PDF is a scan
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
FILE_TYPES = (".pdf", ".docx", *IMAGE_TYPES)
TASK_TYPES = ("exam", "assignment", "project", "reading", "quiz", "other")

SYSTEM_PROMPT = """You are a study planner assistant. Parse the provided college syllabus text and extract everything the student has to study for, prepare or hand in.

Return ONLY a raw JSON object with this exact shape — no prose, no markdown:
{
  "class_name": "Full course name",
  "tasks": [
    {
      "title": "Short descriptive title",
      "type": "exam|assignment|project|reading|quiz|other",
      "due_date": "YYYY-MM-DD or null",
      "description": "Brief context from the syllabus",
      "estimated_hours": <number>,
      "topics": ["..."],
      "check": "What the student should double-check, or an empty string"
    }
  ]
}

Estimated hours guidelines:
- exam: 8–15 (scale with exam weight)
- project: 8–20 (scale with scope)
- assignment: 1–5
- quiz: 1–3
- reading: 1–2 per chapter
- other: 1–3

Reading tasks — important:
- If the syllabus specifies a chapter range (e.g. "Read Chapters 1–5", "Ch. 3 and 4"), create ONE task per chapter, not one combined task.
- Title each: "Read Chapter N" or "Read Chapter N: [Title]" if a chapter title is given.
- Space the due dates evenly across the window leading up to the final reading deadline. If chapters are due each week, assign one per week.
- Estimated hours per chapter: 1–2 hours depending on density.
- If the reading is a single article, paper, or non-chapter assignment with no chapter numbers, create one task for it.

Topics — important:
- exam and quiz: list every chapter or unit it covers, one per entry, in order, e.g. ["Chapter 3", "Chapter 4"]. Work it out from the class schedule when the schedule makes it clear (material taught since the previous exam; everything for a cumulative final).
- Never guess. If the syllabus doesn't show what a test covers, return [].
- project: 3 to 6 short steps in order, e.g. ["Research", "Outline", "Draft", "Edit"], using the syllabus's own milestones if it has them.
- everything else: [].

Leave out:
- School paperwork: tuition, fee, refund, add, drop and withdrawal deadlines.
- Holidays, breaks, office hours, and class meetings or attendance with nothing to prepare.

Recurring tasks:
- If the syllabus mentions a task that repeats on a schedule (e.g. "weekly homework due every Friday", "quiz every Monday"), generate one task per occurrence for the full semester.
- Title them sequentially: "Homework 1", "Homework 2", etc. or "Week 1 Quiz", "Week 2 Quiz", etc.
- Use the syllabus's last day of class or final exam date to determine the last occurrence. If not stated, generate through the last date mentioned in the syllabus.
- Estimated hours per occurrence: same as a single task of that type.
- Cap at 20 occurrences of any single recurring task to avoid runaway output.

Reading dates correctly:
- Schedules are often tables, sometimes with two tables side by side. Match each item to the date in its own row and table. Week numbers and chapter numbers are not dates.
- If a test opens on one day and closes on another, use the closing date and say when it opens in the description.
- If something is due on several dates or in several parts, create one task for each.
- For a recurring task, skip the exceptions the syllabus names (exam weeks, holidays, breaks).
- Schedules contain typos. If a date contradicts the ones around it, use the date that fits the sequence and explain in "check".
- If two parts of the syllabus give different dates for the same item, use the earlier one and give both in "check".

The "check" field:
- Use it only when the student needs to confirm something: conflicting dates, a likely typo, or topics you worked out from the schedule because the syllabus doesn't state them.
- One short, plain sentence, e.g. "The schedule says October 23, but the grading section says October 22."
- Otherwise return "".

If a date is missing or ambiguous, still include the task with "due_date": null so the student can fill it in. If no year is given, use the year that fits the term and today's date. Output tasks sorted by due_date ascending."""


def _attachment(kind: str, media_type: str, data: bytes) -> dict:
    return {"type": kind, "source": {
        "type": "base64", "media_type": media_type, "data": base64.standard_b64encode(data).decode()}}


def _read_pdf(data: bytes) -> tuple[str, dict | None]:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) <= MAX_PAGES_TO_SEE:
                return "", _attachment("document", "application/pdf", data)
            text = "\n\n".join(t for page in pdf.pages if (t := page.extract_text(layout=True)))
    except Exception:
        raise ValueError("That PDF couldn't be opened. It may be damaged or password-protected.")
    if len(text.strip()) < MIN_CHARS:
        raise ValueError(f"That scan is over {MAX_PAGES_TO_SEE} pages. Upload just the schedule pages.")
    return text, None


def _read_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(f.file_size for f in z.infolist()) > MAX_UNZIPPED_BYTES:
                raise ValueError
        lines = []
        # Class schedules are usually tables, so keep them in place among the text
        for block in docx.Document(io.BytesIO(data)).iter_inner_content():
            if isinstance(block, docx.table.Table):
                lines += [" | ".join(dict.fromkeys(c.text.strip() for c in row.cells)) for row in block.rows]
            else:
                lines.append(block.text)
    except Exception:
        raise ValueError("That Word file couldn't be opened. Try saving it as a PDF.")
    return "\n".join(lines)


def read_file(filename: str, data: bytes) -> tuple[str, dict | None]:
    """The syllabus text, or the file itself for Claude to look at."""
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".pdf":
        return _read_pdf(data)
    if ext == ".docx":
        return _read_docx(data), None
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("That photo is over 5 MB. Try a screenshot of it instead.")
    return "", _attachment("image", IMAGE_TYPES[ext], data)


def parse_syllabus(filename: str, data: bytes) -> dict:
    text, attachment = read_file(filename, data)
    if not attachment and not text.strip():
        raise ValueError("No text was found in that file.")
    if len(text) > MAX_CHARS:
        raise ValueError("That file is too long to be a syllabus. Upload just the syllabus pages.")

    today = f"Today is {date.today().isoformat()}.\n\n"
    content = ([attachment, {"type": "text", "text": today + "The syllabus is attached."}] if attachment
               else today + f"Syllabus text:\n\n{text}")
    try:
        # Streamed because long answers can outlast a normal request
        with client.messages.stream(
            model=MODEL, max_tokens=32000, system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}],
        ) as stream:
            resp = stream.get_final_message()
    except anthropic.BadRequestError as e:
        log.warning("Claude refused a syllabus: %s", e)
        if "credit balance" in str(e):
            raise  # our account is out of credit; the file is fine
        raise ValueError("That file couldn't be read. Try a clearer copy or a PDF.")
    if resp.stop_reason == "max_tokens":
        raise ValueError("That syllabus has too many items to read at once. Try splitting the file.")

    # The answer can come after a thinking block
    raw = next((b.text for b in resp.content if b.type == "text"), "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw).strip()

    try:
        return _clean(json.loads(raw))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise ValueError("The syllabus couldn't be read. Please try again.")


def _clean(parsed: dict) -> dict:
    tasks = []
    for t in (parsed.get("tasks") or [])[:MAX_ITEMS]:
        try:
            due = date.fromisoformat(t.get("due_date") or "").isoformat()
        except ValueError:
            due = None
        try:
            hours = min(40.0, max(0.25, float(t.get("estimated_hours") or 1)))
        except ValueError:
            hours = 1.0
        tasks.append({
            "title":           str(t.get("title") or "Untitled")[:MAX_TITLE],
            "type":            t.get("type") if t.get("type") in TASK_TYPES else "other",
            "due_date":        due,
            "description":     str(t.get("description") or "")[:MAX_TEXT],
            "estimated_hours": hours,
            "topics":          [str(x)[:MAX_TITLE] for x in (t.get("topics") or [])[:MAX_TOPICS]],
            "check":           str(t.get("check") or ""),
        })
    return {"class_name": str(parsed.get("class_name") or "New class")[:MAX_TITLE], "tasks": tasks}
