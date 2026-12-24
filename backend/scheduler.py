"""
Generates study sessions by spreading each task's remaining hours across the
days before it is due.

Rules:
- Time is handled in 15-minute units; a task's hours are rounded up to the next one
- Weighted distribution (more time closer to the due date)
- The daily cap is never exceeded, and nothing lands on a vacation day,
  before today, or on the due date itself
- Hours that don't fit on their ideal day move to another day that has room,
  rearranging other tasks' sessions when that is the only way to fit everything
- Priority when it can't all fit: exam > project > quiz > assignment
- Hours that can't fit anywhere are reported as shortfalls, never dropped silently
- Sessions get real start times inside the student's study hours, around busy times
- Sessions the student finished or moved are fixed; everything else is planned around them
- Exam and project sessions say which topics to work on, so everything gets covered
"""
import math
import re
from collections import defaultdict, deque
from datetime import date, timedelta

DAILY_CAP_HOURS = 2.0
UNITS_PER_HOUR = 4  # 15-minute units
UNIT_MINUTES = 15
UNITS_PER_DAY = 24 * UNITS_PER_HOUR

STUDY_START = 9 * 60       # minutes after midnight
STUDY_END = 22 * 60
PREFERRED_START = 18 * 60

SPREAD_DAYS = {
    "exam":       7,
    "project":    14,
    "assignment": 3,
    "quiz":       2,
    "reading":    2,
    "other":      2,
}

PRIORITY = {
    "exam":       4,
    "project":    3,
    "quiz":       2,
    "assignment": 1,
    "reading":    1,
    "other":      1,
}

# Weight per spread length: index 0 = earliest day, last = day before due
_WEIGHTS: dict[int, list[float]] = {
    2:  [0.40, 0.60],
    3:  [0.25, 0.35, 0.40],
    7:  [0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.22],
    14: [0.04, 0.05, 0.05, 0.06, 0.06, 0.07, 0.07,
         0.07, 0.08, 0.08, 0.09, 0.09, 0.10, 0.09],
}


def _weights_for(n: int) -> list[float]:
    if n in _WEIGHTS:
        return _WEIGHTS[n]
    # Linear ramp fallback
    total = sum(range(1, n + 1))
    return [i / total for i in range(1, n + 1)]


def _to_units(hours: float) -> int:
    return max(0, math.ceil(round(hours * UNITS_PER_HOUR, 4)))


def _split(units: int, weights: list[float]) -> list[int]:
    """Split by weight into half-hour pieces, losing nothing to rounding."""
    halves, odd = divmod(units, 2)
    total = sum(weights)
    exact = [halves * w / total for w in weights]
    shares = [int(x) for x in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: (shares[i] - exact[i], -i))
    for i in by_remainder[:halves - sum(shares)]:
        shares[i] += 1
    shares = [2 * x for x in shares]
    shares[max(range(len(shares)), key=lambda i: (shares[i], i))] += odd
    return shares


class _Planner:
    def __init__(self, capacity):
        self.capacity = capacity                  # day -> units allowed (function)
        self.used = defaultdict(int)              # day -> units
        self.plan = defaultdict(lambda: defaultdict(int))  # day -> task_id -> units
        self.days: dict[int, list[date]] = {}     # task_id -> usable days, latest first

    def room(self, day: date) -> int:
        return self.capacity(day) - self.used[day]

    def add(self, day: date, task_id: int, units: int):
        self.used[day] += units
        self.plan[day][task_id] += units
        if self.plan[day][task_id] == 0:
            del self.plan[day][task_id]

    def place_anywhere(self, task_id: int) -> bool:
        """Place one unit, moving other tasks' units along if that frees a slot."""
        came_from: dict[date, tuple] = {}
        queue = deque([(task_id, None)])
        seen_tasks = {task_id}
        while queue:
            mover, from_day = queue.popleft()
            for day in self.days[mover]:
                if day in came_from:
                    continue
                came_from[day] = (mover, from_day)
                if self.room(day) > 0:
                    while day is not None:
                        mover, prev = came_from[day]
                        self.add(day, mover, 1)
                        if prev is not None:
                            self.add(prev, mover, -1)
                        day = prev
                    return True
                for other in self.plan[day]:
                    if other not in seen_tasks:
                        seen_tasks.add(other)
                        queue.append((other, day))
        return False


def _open_slots(day, today, now, start, end, busy, fixed) -> list[bool]:
    """Which 15-minute slots of `day` are available for a new session."""
    slots = [start <= i * UNIT_MINUTES and (i + 1) * UNIT_MINUTES <= end
             for i in range(UNITS_PER_DAY)]

    def block(a: float, b: float):
        for i in range(max(0, int(a // UNIT_MINUTES)), min(UNITS_PER_DAY, math.ceil(b / UNIT_MINUTES))):
            slots[i] = False

    for x in busy:
        overnight = x["end"] <= x["start"]
        if day.weekday() in x["days"]:
            block(x["start"], 24 * 60 if overnight else x["end"])
        if overnight and (day.weekday() - 1) % 7 in x["days"]:
            block(0, x["end"])
    for x in fixed:
        block(x["start"], x["start"] + x["hours"] * 60)
    if day == today:
        block(0, now - 30)  # a session that just started stays where it is
    return slots


def _take_slots(slots: list[bool], units: int, preferred: int) -> list[tuple[int, int]]:
    """Claim `units` slots near the preferred time, in one piece when possible."""
    first = preferred // UNIT_MINUTES
    order = list(range(first, UNITS_PER_DAY)) + list(range(first - 1, -1, -1))
    pieces = []
    while units:
        for size in range(units, 0, -1):
            at = next((i for i in order if i + size <= UNITS_PER_DAY and all(slots[i:i + size])), None)
            if at is not None:
                break
        else:
            break
        slots[at:at + size] = [False] * size
        pieces.append((at * UNIT_MINUTES, size))
        units -= size
    return pieces


MAX_FOCUS = 60
# "Chapter 3", "Ch. 3: Memory" or "Unit 3 - Memory", but not "Chapters 1-5"
_NUMBERED = re.compile(r"([A-Za-z]+)\.?\s*(\d+)(?:\s*[:(].*|\s+[-–—]\s+\D.*)?", re.S)


def join_topics(topics: list[str]) -> str:
    """["Chapter 3", "Chapter 4: Memory"] -> "Chapters 3–4"; ["Module 0", "Module 2"] -> "Modules 0, 2".
    A long list of names becomes "Supply and demand, and 4 more"."""
    if len(topics) < 2:
        return "".join(topics)
    parts = [_NUMBERED.fullmatch(t.strip()) for t in topics]
    if all(parts):
        words = {re.sub(r"^(ch|chap)$", "chapter", p.group(1).lower()) for p in parts}
        if len(words) == 1:
            n = sorted({int(p.group(2)) for p in parts})
            word = words.pop().capitalize()
            if len(n) == 1:
                return f"{word} {n[0]}"
            run = n == list(range(n[0], n[-1] + 1))
            return f"{word}s " + (f"{n[0]}–{n[-1]}" if run else ", ".join(map(str, n)))
    joined = ", ".join(topics)
    return joined if len(joined) <= MAX_FOCUS else f"{topics[0]}, and {len(topics) - 1} more"


def _assign_topics(task: dict, blocks: list[dict]):
    """Spread the topics not yet covered over the task's upcoming sessions, in order."""
    topics = task.get("topics") or []
    if not topics or not blocks:
        return
    blocks.sort(key=lambda b: (b["date"], b["start"]))
    covered = {t for b in task["_finished"] for t in b.get("topics", [])}
    left = [t for t in topics if t not in covered]
    is_test = task["type"] in ("exam", "quiz")

    # Tests end with a review of everything, once there's a session to spare
    if is_test and (not left or len(blocks) > 1):
        *working, last = blocks
        last["focus"] = f"Review {join_topics(topics)}"
        if not left:
            for b in working:
                b["focus"] = last["focus"]
            return
    else:
        working = blocks

    n, k = len(left), len(working)
    for i, b in enumerate(working):
        share = left[i * n // k:(i + 1) * n // k] or [left[i * n // k]]
        # A topic spread over several sessions counts as covered after its last one
        finishes = [t for j, t in enumerate(left) if j in range(i * n // k, (i + 1) * n // k)]
        b["topics"] = finishes
        b["focus"] = ("Study " if is_test else "") + join_topics(share)


def generate_study_plan(
    tasks: list[dict],
    today: date | None = None,
    vacations: list[dict] | None = None,
    settings: dict | None = None,
    sessions: list[dict] | None = None,
    busy: list[dict] | None = None,
    skips: set[tuple[int, str]] | None = None,
    now: int = 0,
) -> dict:
    """
    Returns {"blocks": [...], "shortfalls": [...]}.

    `sessions` are the ones the student touched: finished (done) or moved to a
    set time. Finished ones count toward the task's hours. A moved one that was
    missed counts for nothing, so its hours are planned again.
    `busy` is [{days: [0=Mon..6], start, end}] in minutes; `skips` holds
    (task_id, date) pairs the student said no to; `now` is minutes after midnight.
    """
    today = today or date.today()
    s = settings or {}
    busy, skips = busy or [], skips or set()
    cap_units = int(float(s.get("daily_cap", DAILY_CAP_HOURS)) * UNITS_PER_HOUR)
    study_start = int(s.get("study_start", STUDY_START))
    study_end = int(s.get("study_end", STUDY_END))
    preferred = int(s.get("preferred_start", PREFERRED_START))

    vacation_dates: set[date] = set()
    for v in (vacations or []):
        d = date.fromisoformat(v["start_date"])
        end = date.fromisoformat(v["end_date"])
        while d <= end:
            vacation_dates.add(d)
            d += timedelta(days=1)

    by_id = {t["id"]: t for t in tasks}
    finished: dict[int, list] = defaultdict(list)
    moved: dict[int, list] = defaultdict(list)
    fixed_by_day: dict[str, list] = defaultdict(list)
    for x in (sessions or []):
        task = by_id.get(x["task_id"])
        if x["done"]:
            finished[x["task_id"]].append(x)
        elif task and today.isoformat() <= x["date"] < task["due_date"]:
            moved[x["task_id"]].append(x)
        else:
            continue
        fixed_by_day[x["date"]].append(x)

    slot_cache: dict[date, list[bool]] = {}

    def slots(day: date) -> list[bool]:
        if day not in slot_cache:
            slot_cache[day] = _open_slots(day, today, now, study_start, study_end,
                                          busy, fixed_by_day[day.isoformat()])
        return slot_cache[day]

    capacity_cache: dict[date, int] = {}

    def capacity(day: date) -> int:
        if day not in capacity_cache:
            fixed = sum(_to_units(x["hours"]) for x in fixed_by_day[day.isoformat()])
            capacity_cache[day] = max(0, min(cap_units - fixed, sum(slots(day))))
        return capacity_cache[day]

    planner = _Planner(capacity)
    pending = []
    for task in tasks:
        due = date.fromisoformat(task["due_date"])
        saved = finished[task["id"]] + moved[task["id"]]
        units = _to_units(task["estimated_hours"] - sum(x["hours"] for x in saved))
        if due <= today or units == 0:
            continue
        # A day already holding one of this task's saved sessions doesn't get another
        taken = {x["date"] for x in saved}
        days = [today + timedelta(days=i) for i in range((due - today).days)]
        days = [d for d in days if d not in vacation_dates
                and d.isoformat() not in taken
                and (task["id"], d.isoformat()) not in skips]
        planner.days[task["id"]] = days[::-1]
        pending.append((task, due, days, units))

    pending.sort(key=lambda p: (-PRIORITY.get(p[0]["type"], 1), p[1], p[0]["id"]))

    leftover: dict[int, int] = {}
    # First pass: ideal days. Second pass: find room for whatever didn't fit.
    for task, due, days, units in pending:
        spread = int(s.get(f"spread_{task['type']}", SPREAD_DAYS.get(task["type"], 3)))
        window = [d for d in days if d >= due - timedelta(days=spread)] or days[-spread:]
        if window:
            for day, share in zip(window, _split(units, _weights_for(len(window)))):
                fits = min(share, max(0, planner.room(day)))
                if fits:
                    planner.add(day, task["id"], fits)
                    units -= fits
        leftover[task["id"]] = units

    shortfalls = []
    for task, due, days, _ in pending:
        left = leftover[task["id"]]
        while left and planner.place_anywhere(task["id"]):
            left -= 1
        if left:
            shortfalls.append({
                "task_id":    task["id"],
                "task_title": task["title"],
                "class_id":   task.get("class_id"),
                "class_name": task.get("class_name", ""),
                "due_date":   due.isoformat(),
                "hours":      left / UNITS_PER_HOUR,
            })

    rank = {p[0]["id"]: i for i, p in enumerate(pending)}
    upcoming: dict[int, list] = defaultdict(list)
    for day in sorted(planner.plan):
        for task_id, units in sorted(planner.plan[day].items(), key=lambda x: rank[x[0]]):
            for start, size in _take_slots(slots(day), units, preferred):
                upcoming[task_id].append(
                    _block(by_id[task_id], day.isoformat(), start, size / UNITS_PER_HOUR))
    for task_id, xs in moved.items():
        upcoming[task_id] += [_block(by_id[task_id], x["date"], x["start"], x["hours"], id=x["id"])
                              for x in xs]

    blocks = []
    for task_id, task_blocks in upcoming.items():
        _assign_topics({**by_id[task_id], "_finished": finished[task_id]}, task_blocks)
        blocks += task_blocks
    blocks.sort(key=lambda b: (b["date"], b["start"]))
    return {"blocks": blocks, "shortfalls": shortfalls}


def _block(task: dict, day: str, start: int, hours: float, id=None, done=False, focus="", topics=()) -> dict:
    return {
        "id":         id,
        "date":       day,
        "start":      start,
        "due_date":   task["due_date"],
        "task_id":    task["id"],
        "task_title": task["title"],
        "class_id":   task.get("class_id"),
        "class_name": task.get("class_name", ""),
        "color":      task.get("color", "#6366f1"),
        "hours":      hours,
        "type":       task["type"],
        "done":       done,
        "focus":      focus,
        "topics":     list(topics),
    }


def finished_blocks(tasks: list[dict], sessions: list[dict]) -> list[dict]:
    by_id = {t["id"]: t for t in tasks}
    return [
        _block(by_id[x["task_id"]], x["date"], x["start"], x["hours"],
               id=x["id"], done=True, focus=x["focus"], topics=x["topics"])
        for x in sessions if x["done"] and x["task_id"] in by_id
    ]
