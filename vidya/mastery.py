"""Deterministic evidence of understanding and review scheduling."""
from datetime import UTC, datetime, timedelta

INTERVALS = (1, 3, 7)


def utcnow():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def profile(attempts):
    independent = [item for item in attempts if not item["assisted"]]
    score = None
    weak = False
    misses = set()
    stage = 0
    due = None
    for attempt in attempts:
        mark = attempt["score"]
        if mark < 4:
            misses.add(attempt["question"])
            weak |= len(misses) >= 2
        if not attempt["assisted"]:
            score = mark if score is None else 0.65 * score + 0.35 * mark
            if mark >= 8 and score >= 6 and weak:
                weak = False
                misses.clear()
        date = datetime.fromisoformat(attempt["date"])
        if due is None or mark < 6 or attempt["assisted"]:
            stage = 0
            due = date + timedelta(days=INTERVALS[0])
        elif attempt["mode"] == "revision" and date >= due and mark >= 8:
            stage = min(stage + 1, len(INTERVALS) - 1)
            due = date + timedelta(days=INTERVALS[stage])
    recent = independent[-3:]
    mastered = len(recent) == 3 and all(a["score"] >= 8 for a in recent) and any(a["mode"] == "transfer" for a in recent)
    state = ("Not assessed" if not attempts else "Weak" if weak else "Mastered" if mastered
             else "Proficient" if score is not None and score >= 7 else "Developing")
    return {"state": state, "score": round(score, 1) if score is not None else None,
            "attempts": len(attempts), "independent": len(independent),
            "due": due.isoformat() if due else None, "interval": INTERVALS[stage] if due else None}


def difficulty(attempts):
    recent = [item["score"] for item in attempts if not item["assisted"]][-3:]
    if len(recent) < 2:
        return "Intermediate"
    if all(mark >= 8 for mark in recent):
        return "Advanced"
    if sum(mark < 6 for mark in recent) >= 2:
        return "Foundation"
    return "Intermediate"
