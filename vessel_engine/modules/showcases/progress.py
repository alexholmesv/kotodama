"""Showcase progress: reads a unit's sessions and roll call, applies eligibility.py.

A session of a unit is a stored session row inside the unit's date range that is not cancelled
(Meetup sync), or, for any day of the range with no row, the class's own weekday. Future
weekdays are projected too (decided 2026-11-19), so a unit that runs Jan-Mar shows its full
total from day one and a percentage requirement stays stable. A stored 'cancelled' row removes
a day. Past days follow the same rule the Attendance page uses (vessel_engine/db/attendance_week.py).
"""
from datetime import date, timedelta

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.attendance_state import STATUSES as KNOWN_MARKS, ensure_attendance_schema
from vessel_engine.db.schedule import get_enrolled_members_for_class
from vessel_engine.db.session_rsvps import get_calendar_sessions
from vessel_engine.modules.showcases.db import ensure_schema, get_unit
from vessel_engine.modules.showcases.eligibility import evaluate, longest_streak, required_sessions
from vessel_engine.modules.showcases.validation import ShowcaseUnitError
from vessel_engine.vessel_clock import vessel_today

CANCELLED = "cancelled"


# ── Sessions of a unit ───────────────────────────────────────────────────────
def unit_session_dates(tenant: dict, unit: dict, today: str | None = None) -> list[str]:
    """ISO dates of the unit's non-cancelled sessions, oldest first.

    `today` is kept for callers and tests; projection no longer depends on it.
    """
    class_id = unit["class_id"]
    rows = [r for r in get_calendar_sessions(tenant, unit["start_date"], unit["end_date"])
            if r["class_id"] == class_id]
    stored = {r["date"]: r["status"] for r in rows}
    weekday = _class_weekday(tenant, class_id)
    if weekday:
        for day in _days_between(unit["start_date"], unit["end_date"]):
            if date.fromisoformat(day).strftime("%A").lower() == weekday:
                stored.setdefault(day, "scheduled")
    return sorted(day for day, status in stored.items() if status != CANCELLED)


def _class_weekday(tenant: dict, class_id: str) -> str:
    row = fetch_one(f"SELECT schedule_day FROM {_p(tenant)}_classes WHERE id = ?",
                    (class_id,), db=_db(tenant))
    return ((row or {}).get("schedule_day") or "").strip().lower()


def _days_between(start: str, end: str) -> list[str]:
    """Every ISO date from start to end inclusive; empty when end is before start."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]


def describe_unit(tenant: dict, unit: dict, today: str | None = None) -> dict:
    """What a unit's requirement means today, for the editor's 'Needs 9 of 12 sessions' line.

    Returns:
        {total_sessions, required_sessions, unreachable}; `unreachable` is True when the
        requirement is larger than the unit's sessions, so nobody could qualify.
    """
    total = len(unit_session_dates(tenant, unit, today))
    required = required_sessions(unit["threshold_type"], unit["threshold_value"], total)
    return {"total_sessions": total, "required_sessions": required,
            "unreachable": total > 0 and required > total}


# ── Roll call ────────────────────────────────────────────────────────────────
def unit_marks(tenant: dict, unit: dict) -> dict[str, dict[str, str]]:
    """Roll call inside the unit's range as {client_id: {ISO date: status}}.

    Legacy rows without session_date use the day they were checked in. When a student has
    two rows for one day the latest wins, same as vessel_engine/db/attendance_state.py.
    """
    ensure_attendance_schema(tenant)  # session_date is added lazily, a quiet vessel may lack it
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT client_id, COALESCE(session_date, date(checked_in_at)) AS day, notes "
        f"FROM {p}_attendance WHERE class_id = ? "
        f"AND COALESCE(session_date, date(checked_in_at)) BETWEEN ? AND ? "
        f"ORDER BY checked_in_at", (unit["class_id"], unit["start_date"], unit["end_date"]), db=db)
    marks: dict[str, dict[str, str]] = {}
    for row in rows:
        if row["notes"] in KNOWN_MARKS:
            marks.setdefault(row["client_id"], {})[row["day"]] = row["notes"]
    return marks


# ── Progress ─────────────────────────────────────────────────────────────────
def unit_progress(tenant: dict, unit_id: str, today: str | None = None) -> dict:
    """Everyone's progress in one unit.

    Students are the class's enrolled members plus anyone with roll call in the unit.
    Returns:
        {"unit": row, "session_dates": [...], "students": [{client_id, full_name, attended,
         total, required, to_go, pending, status}, ...]} ordered by name.
    Raises:
        ShowcaseUnitError: unknown unit.
    """
    ensure_schema(tenant)
    unit = get_unit(tenant, unit_id)
    if unit is None:
        raise ShowcaseUnitError("Showcase unit not found.")
    today = today or vessel_today(tenant).isoformat()
    session_dates = unit_session_dates(tenant, unit, today)
    marks = unit_marks(tenant, unit)
    students = [
        {"client_id": cid, "full_name": name,
         **evaluate(session_dates, marks.get(cid, {}), unit["threshold_type"],
                    unit["threshold_value"], today)}
        for cid, name in _student_names(tenant, unit, marks).items()]
    students.sort(key=lambda s: (s["full_name"].lower(), s["client_id"]))
    return {"unit": unit, "session_dates": session_dates, "students": students}


def student_unit_progress(tenant: dict, unit: dict, client_id: str, today: str | None = None) -> dict:
    """One student's numbers in one unit: evaluate() plus `streak` (longest attended run)."""
    today = today or vessel_today(tenant).isoformat()
    session_dates = unit_session_dates(tenant, unit, today)
    marks = unit_marks(tenant, unit).get(client_id, {})
    result = evaluate(session_dates, marks, unit["threshold_type"], unit["threshold_value"], today)
    return {**result, "streak": longest_streak(session_dates, marks)}


def _student_names(tenant: dict, unit: dict, marks: dict) -> dict[str, str]:
    """{client_id: full_name} for enrolled members and anyone marked in the unit."""
    names = {m["id"]: m["full_name"] for m in get_enrolled_members_for_class(tenant, unit["class_id"])}
    missing = [cid for cid in marks if cid not in names]
    if missing:
        placeholders = ",".join("?" for _ in missing)
        rows = fetch_all(f"SELECT id, full_name FROM {_p(tenant)}_clients "
                         f"WHERE id IN ({placeholders}) AND is_active = 1", tuple(missing), db=_db(tenant))
        names.update({r["id"]: r["full_name"] for r in rows})
    return names
