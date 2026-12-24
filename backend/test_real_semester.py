"""A real workload: four Spring 2026 classes, with dates taken from public syllabi
at Midwestern State (Biol 1114, General Psychology), Purdue (History 104) and
CU Boulder (Econ 3818, whose midterm dates are filled in the way a student would).
"""
from datetime import date

from scheduler import generate_study_plan, join_topics

T = []


def add(cls, title, type_, due, hours, topics=()):
    T.append({"id": len(T) + 1, "title": title, "type": type_, "due_date": f"2026-{due}",
              "estimated_hours": hours, "topics": list(topics), "class_name": cls})


def named(word, numbers):
    return [f"{word} {n}" for n in numbers]


for title, due, hours, chapters in [
    ("Exam 1", "02-12", 10, range(2, 6)), ("Exam 2", "03-17", 10, range(6, 11)),
    ("Exam 3", "04-16", 10, range(11, 15)), ("Lab final", "05-05", 6, ()), ("Final", "05-12", 13, range(15, 19)),
]:
    add("Biology", title, "exam", due, hours, named("Chapter", chapters))
for chapter, due in [(2, "01-20"), (3, "01-27"), (4, "01-29"), (5, "02-03"), (6, "02-17"), (7, "02-19"),
                     (8, "02-24"), (9, "03-03"), (10, "03-05"), (11, "03-19"), (13, "03-24"), (12, "03-31"),
                     (14, "04-07"), (15, "04-21"), (16, "04-28"), (17, "04-28"), (18, "05-05")]:
    add("Biology", f"Read Chapter {chapter}", "reading", due, 1.5)
add("History", "Midterm", "project", "03-08", 8, ["Outline", "Draft", "Edit"])
add("History", "Final", "project", "05-05", 10, ["Outline", "Draft", "Edit"])
for chapter, due in [(14, "01-18"), (15, "01-25"), (16, "02-01"), (18, "02-08"), (19, "02-15"), (22, "03-01"),
                     (25, "03-15"), (26, "03-29"), (27, "04-05"), (28, "04-12"), (29, "04-26")]:
    add("History", f"Read Chapter {chapter}", "reading", due, 1.5)
for due in "01-18 01-25 02-01 02-08 02-15 02-22 03-01 03-29 04-05 04-12 04-19 05-03".split():
    add("History", f"Weekly activity, {due}", "assignment", due, 1)
for title, due, chapters in [("Exam 1", "02-10", (1, 2)), ("Exam 2", "02-28", (4, 11)), ("Exam 3", "03-24", (9,)),
                             ("Exam 4", "04-14", (6, 14)), ("Final", "05-12", (15, 16))]:
    add("Psychology", title, "exam", due, 8, named("Chapter", chapters))
add("Psychology", "Skills quiz", "quiz", "02-06", 2, ["Chapter 2"])
add("Psychology", "Ethics assessment", "assignment", "04-05", 3)
add("Psychology", "Research paper", "project", "05-04", 8)
for title, due, hours, modules in [("Midterm 1", "02-19", 10, range(5)), ("Midterm 2", "04-02", 10, range(5, 9)),
                                   ("Final", "04-30", 13, range(9, 13))]:
    add("Economics", title, "exam", due, hours, named("Module", modules))

WEEK = [  # classes, plus a job three evenings a week
    {"days": [0, 2, 4], "start": 540, "end": 840}, {"days": [1, 3], "start": 570, "end": 810},
    {"days": [1, 3, 5], "start": 1020, "end": 1290},
]


def test_a_full_semester_fits_and_covers_everything():
    plan = generate_study_plan(T, date(2026, 1, 12), busy=WEEK)
    assert plan["shortfalls"] == []
    assert sum(b["hours"] for b in plan["blocks"]) == sum(t["estimated_hours"] for t in T)
    assert min(b["hours"] for b in plan["blocks"]) >= 0.5
    for t in T:
        covered = [x for b in plan["blocks"] if b["task_id"] == t["id"] for x in b["topics"]]
        assert covered == t["topics"], t["title"]


def test_missing_the_first_week_is_recoverable():
    start = date(2026, 1, 19)
    plan = generate_study_plan([t for t in T if t["due_date"] > "2026-01-19"], start, busy=WEEK)
    assert plan["shortfalls"] == []


def test_missing_three_weeks_gives_an_early_warning_that_more_hours_would_fix():
    start, left = date(2026, 2, 2), [t for t in T if t["due_date"] > "2026-02-02"]
    short = generate_study_plan(left, start, busy=WEEK)["shortfalls"]
    assert short and max(s["due_date"] for s in short) < "2026-03-01"
    assert generate_study_plan(left, start, busy=WEEK, settings={"daily_cap": 4})["shortfalls"] == []


def test_topic_names():
    assert join_topics(named("Module", range(5))) == "Modules 0–4"
    assert join_topics(["Ch. 4", "Ch. 11"]) == "Chapters 4, 11"
    assert join_topics(["Chapter 1", "Module 2"]) == "Chapter 1, Module 2"
    assert join_topics(["Outline", "Draft"]) == "Outline, Draft"
