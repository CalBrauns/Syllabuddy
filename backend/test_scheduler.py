import random
from collections import defaultdict
from datetime import date, timedelta

import pytest

from scheduler import generate_study_plan, join_topics

T = date(2027, 2, 1)


def task(i, type_, due, hours):
    return {"id": i, "title": f"{type_} {i}", "type": type_, "due_date": due, "estimated_hours": hours}


def total(plan):
    return sum(b["hours"] for b in plan["blocks"])


def test_trip_moves_hours_instead_of_dropping_them():
    trip = [{"start_date": "2027-02-22", "end_date": "2027-02-24"}]
    p = generate_study_plan([task(1, "exam", "2027-02-26", 10)], T, trip)
    assert total(p) == 10 and not p["shortfalls"]
    assert not any("2027-02-22" <= b["date"] <= "2027-02-24" for b in p["blocks"])


def test_back_to_back_exams_all_fit():
    p = generate_study_plan([task(1, "exam", "2027-02-25", 10), task(2, "exam", "2027-02-26", 10)], T)
    assert total(p) == 20 and not p["shortfalls"]


def test_impossible_hours_are_reported():
    p = generate_study_plan([task(1, "exam", "2027-02-04", 10)], T)
    assert total(p) == 6 and p["shortfalls"][0]["hours"] == 4


def test_flexible_exam_makes_room_for_urgent_quiz():
    p = generate_study_plan([task(1, "exam", "2027-02-05", 6), task(2, "quiz", "2027-02-02", 2)], T)
    assert total(p) == 8 and not p["shortfalls"]


def test_missed_session_is_replanned_and_finished_one_counts():
    exam = [task(1, "exam", "2027-02-10", 8)]
    done = [{"task_id": 1, "date": "2027-02-03", "start": 1080, "hours": 1, "done": True, "id": 1, "focus": "", "topics": []}]
    p = generate_study_plan(exam, date(2027, 2, 5), sessions=done)
    assert total(p) == 7


def test_finishing_today_adds_nothing_more_today():
    exam = [task(1, "exam", "2027-02-05", 6)]
    done = [{"task_id": 1, "date": "2027-02-01", "start": 1080, "hours": 1, "done": True, "id": 1, "focus": "", "topics": []}]
    p = generate_study_plan(exam, T, sessions=done)
    assert not any(b["date"] == "2027-02-01" for b in p["blocks"])


def test_random_semesters_never_lose_hours_or_break_the_cap():
    rng = random.Random(1)
    for _ in range(150):
        tasks = [
            task(i, rng.choice(["exam", "project", "quiz", "assignment", "reading"]),
                 (T + timedelta(days=rng.randint(1, 60))).isoformat(), rng.randint(1, 48) / 4)
            for i in range(rng.randint(1, 20))
        ]
        p = generate_study_plan(tasks, T, [{"start_date": "2027-02-10", "end_date": "2027-02-13"}])
        got, days = defaultdict(float), defaultdict(float)
        due = {t["id"]: t["due_date"] for t in tasks}
        for b in p["blocks"]:
            got[b["task_id"]] += b["hours"]
            days[b["date"]] += b["hours"]
            assert T.isoformat() <= b["date"] < due[b["task_id"]]
            assert not "2027-02-10" <= b["date"] <= "2027-02-13"
        for x in p["shortfalls"]:
            got[x["task_id"]] += x["hours"]
        assert all(got[t["id"]] == t["estimated_hours"] for t in tasks)
        assert max(days.values(), default=0) <= 2
        # Nothing is reported short while a day before its due date has room
        for x in p["shortfalls"]:
            d = T
            while d.isoformat() < x["due_date"]:
                if not "2027-02-10" <= d.isoformat() <= "2027-02-13":
                    assert days[d.isoformat()] == 2
                d += timedelta(days=1)


SHIFTS = [{"days": [0, 1, 2, 3, 4], "start": 17 * 60, "end": 21 * 60}]


def saved(i, day, start, hours, done, topics=()):
    return {"id": i, "task_id": 1, "date": day, "start": start, "hours": hours,
            "done": done, "focus": "", "topics": list(topics)}


def test_sessions_avoid_busy_times_and_each_other():
    tasks = [task(1, "exam", "2027-02-26", 10), task(2, "project", "2027-02-25", 12), task(3, "quiz", "2027-02-24", 2)]
    p = generate_study_plan(tasks, T, busy=SHIFTS, settings={"daily_cap": 4})
    seen = set()
    for b in p["blocks"]:
        slots = {(b["date"], m) for m in range(b["start"], b["start"] + int(b["hours"] * 60), 15)}
        assert not slots & seen
        seen |= slots
        for _, m in slots:
            assert 9 * 60 <= m < 22 * 60
            if date.fromisoformat(b["date"]).weekday() < 5:
                assert not 17 * 60 <= m < 21 * 60
    assert total(p) == 24


def test_overnight_shift_blocks_the_next_morning():
    shift = [{"days": [0], "start": 22 * 60, "end": 10 * 60}]
    p = generate_study_plan([task(1, "quiz", "2027-02-03", 2)], date(2027, 2, 2), busy=shift, settings={"study_end": 11 * 60})
    assert [(b["start"], b["hours"]) for b in p["blocks"]] == [(600, 1)]
    assert p["shortfalls"][0]["hours"] == 1


def test_moved_session_stays_put_and_its_old_day_stays_free():
    p = generate_study_plan([task(1, "exam", "2027-02-10", 8)], T,
                            sessions=[saved(9, "2027-02-04", 600, 1, False)], skips={(1, "2027-02-06")})
    assert total(p) == 8
    assert [(b["start"], b["id"]) for b in p["blocks"] if b["date"] == "2027-02-04"] == [(600, 9)]
    assert not any(b["date"] == "2027-02-06" for b in p["blocks"])


def test_missed_moved_session_is_planned_again():
    p = generate_study_plan([task(1, "exam", "2027-02-10", 6)], date(2027, 2, 5),
                            sessions=[saved(9, "2027-02-04", 600, 1, False)])
    assert total(p) == 6


def test_every_chapter_is_covered_then_reviewed():
    exam = {**task(1, "exam", "2027-02-10", 8), "topics": [f"Chapter {i}" for i in range(3, 6)]}
    p = generate_study_plan([exam], T)
    assert [t for b in p["blocks"] for t in b["topics"]] == exam["topics"]
    assert p["blocks"][0]["focus"] == "Study Chapter 3"
    assert p["blocks"][-1]["focus"] == "Review Chapters 3–5"


def test_missed_chapter_comes_back_and_finished_one_does_not():
    exam = {**task(1, "exam", "2027-02-10", 8), "topics": ["Chapter 3", "Chapter 4", "Chapter 5"]}
    p = generate_study_plan([exam], date(2027, 2, 7), sessions=[saved(9, "2027-02-04", 600, 1, True, ["Chapter 3"])])
    assert [t for b in p["blocks"] for t in b["topics"]] == ["Chapter 4", "Chapter 5"]


def test_nothing_is_planned_earlier_today():
    p = generate_study_plan([task(1, "quiz", "2027-02-02", 2)], T, now=20 * 60)
    assert min(b["start"] for b in p["blocks"]) >= 19 * 60 + 30


def test_no_fifteen_minute_scraps_when_there_is_room():
    p = generate_study_plan([task(1, "project", "2027-02-26", 6)], T)
    assert min(b["hours"] for b in p["blocks"]) >= 0.5


@pytest.mark.parametrize("topics, title", [
    (["Chapter 3"], "Chapter 3"),
    (["Module 1: Graphs; Describing Distributions"], "Module 1: Graphs; Describing Distributions"),
    (["Module 0: Intro to R", "Module 1: Graphs (part 2)", "Module 2 - Sampling"], "Modules 0–2"),
    (["Ch. 11", "Chapter 13", "Chapter 12: DNA"], "Chapters 11–13"),
    (["Module 0", "Module 2"], "Modules 0, 2"),
    (["Chapters 1-5", "Chapters 6-9"], "Chapters 1-5, Chapters 6-9"),
    (["Outline", "Draft"], "Outline, Draft"),
    (["Supply and demand in open markets", "Elasticity of demand", "Consumer choice"],
     "Supply and demand in open markets, and 2 more"),
])
def test_session_titles_stay_short(topics, title):
    assert join_topics(topics) == title
