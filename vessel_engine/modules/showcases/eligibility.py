"""Showcase eligibility rules: pure functions, no database.

A student is measured against the sessions of one showcase unit. Only roll-call marks
`present` and `late` count as attended (the same statuses that earn attendance points).
"""
from vessel_engine.modules.showcases.validation import THRESHOLD_PERCENT

# ── Constants ────────────────────────────────────────────────────────────────
ATTENDED_STATUSES = ("present", "late")
PERCENT_DIVISOR = 100

STATUS_ELIGIBLE = "eligible"              # already attended enough sessions
STATUS_CAN_QUALIFY = "can_qualify"        # not yet, but can still reach the requirement
STATUS_CANNOT_QUALIFY = "cannot_qualify"  # cannot reach it even by attending every remaining session


def required_sessions(threshold_type: str, threshold_value: int, total_sessions: int) -> int:
    """Sessions a student must attend: the fixed number, or the percentage rounded up.

    Example: 70% of 12 sessions = 8.4 -> 9.
    """
    if threshold_type == THRESHOLD_PERCENT:
        return -(-threshold_value * total_sessions // PERCENT_DIVISOR)  # ceiling division
    return threshold_value


def classify(attended: int, pending: int, required: int, total_sessions: int) -> str:
    """Eligibility status from the counts.

    A unit with no sessions yet (none synced or scheduled) decides nothing, so it is
    `can_qualify` rather than a misleading `cannot_qualify`.
    """
    if total_sessions == 0:
        return STATUS_CAN_QUALIFY
    if attended >= required:
        return STATUS_ELIGIBLE
    if attended + pending >= required:
        return STATUS_CAN_QUALIFY
    return STATUS_CANNOT_QUALIFY


def count_pending(session_dates: list[str], marks: dict[str, str], today: str) -> int:
    """Sessions the student can still attend: later than today, or today and not marked yet.

    A past session with no mark is a missed one, never pending.
    """
    return sum(1 for day in session_dates
               if day > today or (day == today and day not in marks))


def evaluate(session_dates: list[str], marks: dict[str, str], threshold_type: str,
             threshold_value: int, today: str) -> dict:
    """Progress of one student in one unit.

    Args:
        session_dates: ISO dates of the unit's non-cancelled sessions.
        marks: the student's roll call as {ISO date: 'present'|'late'|'absent'}.
        today: ISO date; decides which sessions are still ahead.
    Returns:
        {attended, total, required, to_go, pending, status}; `to_go` is how many more
        sessions the student must attend (0 once eligible).
    """
    total = len(session_dates)
    attended = sum(1 for day in session_dates if marks.get(day) in ATTENDED_STATUSES)
    pending = count_pending(session_dates, marks, today)
    required = required_sessions(threshold_type, threshold_value, total)
    return {"attended": attended, "total": total, "required": required,
            "to_go": max(required - attended, 0), "pending": pending,
            "status": classify(attended, pending, required, total)}


def longest_streak(session_dates: list[str], marks: dict[str, str]) -> int:
    """Longest run of consecutive sessions of the unit the student attended.

    Sessions are taken in date order; an absence or a session with no mark ends a run.
    Example: attended, attended, absent, attended -> 2.
    """
    best = run = 0
    for day in sorted(session_dates):
        run = run + 1 if marks.get(day) in ATTENDED_STATUSES else 0
        best = max(best, run)
    return best
