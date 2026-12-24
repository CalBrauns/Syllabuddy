"""
Syllabus PDF parser.
Extracts text with pdfplumber, sends to Claude, returns structured task list.
"""
import json
from datetime import date
import re
import pdfplumber
import anthropic

client = anthropic.Anthropic()

MAX_CHARS = 150_000
TASK_TYPES = ("exam", "assignment", "project", "reading", "quiz", "other")

SYSTEM_PROMPT = """You are a study planner assistant. Parse the provided college syllabus text and extract every graded item, due date, exam, and major deadline.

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
      "topics": ["..."]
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

Recurring tasks:
- If the syllabus mentions a task that repeats on a schedule (e.g. "weekly homework due every Friday", "quiz every Monday"), generate one task per occurrence for the full semester.
- Title them sequentially: "Homework 1", "Homework 2", etc. or "Week 1 Quiz", "Week 2 Quiz", etc.
- Use the syllabus's last day of class or final exam date to determine the last occurrence. If not stated, generate through the last date mentioned in the syllabus.
- Estimated hours per occurrence: same as a single task of that type.
- Cap at 20 occurrences of any single recurring task to avoid runaway output.

If a date is missing or ambiguous, still include the task with "due_date": null so the student can fill it in. If no year is given, use the year that fits the term and today's date. Output tasks sorted by due_date ascending."""


def extract_text(pdf_bytes: bytes) -> str:
    import io
    text_parts = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text_parts.append(t)
    return "\n\n".join(text_parts)


def parse_syllabus(pdf_bytes: bytes) -> dict:
    raw_text = extract_text(pdf_bytes)
    if not raw_text.strip():
        raise ValueError("No text could be extracted from the PDF.")
    if len(raw_text) > MAX_CHARS:
        raise ValueError("That PDF is too long to be a syllabus. Upload just the syllabus pages.")

    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Today is {date.today().isoformat()}.\n\nSyllabus text:\n\n{raw_text}"}],
    )

    if resp.stop_reason == "max_tokens":
        raise ValueError("That syllabus has too many items to read at once. Try splitting the PDF.")

    raw = resp.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw).strip()

    try:
        return _clean(json.loads(raw))
    except (json.JSONDecodeError, AttributeError, TypeError):
        raise ValueError("The syllabus couldn't be read. Please try again.")


def _clean(parsed: dict) -> dict:
    tasks = []
    for t in parsed.get("tasks") or []:
        try:
            due = date.fromisoformat(t.get("due_date") or "").isoformat()
        except ValueError:
            due = None
        try:
            hours = min(40.0, max(0.25, float(t.get("estimated_hours") or 1)))
        except ValueError:
            hours = 1.0
        tasks.append({
            "title":           str(t.get("title") or "Untitled"),
            "type":            t.get("type") if t.get("type") in TASK_TYPES else "other",
            "due_date":        due,
            "description":     str(t.get("description") or ""),
            "estimated_hours": hours,
            "topics":          [str(x) for x in t.get("topics") or []],
        })
    return {"class_name": str(parsed.get("class_name") or "New class"), "tasks": tasks}
