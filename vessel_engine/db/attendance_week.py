"""vessel_engine/db/attendance_week.py — every class instance of one week, for the Attendance page.

Attendance belongs to a single class on a single day, so the page lists sessions, not classes.
A session is a stored session row (Meetup sync; may be cancelled) or, for a past/present day with no
row, the class's own weekday (same rule as is_real_session). Future dates only exist as stored rows.
"""
from datetime import date, timedelta

from vessel_engine.db import _db, _p, get_classes
from vessel_engine.db.attendance_state import get_attendance_for_day
from vessel_engine.db.session_rsvps import get_calendar_sessions
from vessel_engine.vessel_clock import vessel_today


FUTURE_DAY = "Attendance can only be marked for classes up to today."


def is_future_day(day: str, today: date | None = None) -> bool:
    """True when the ISO date is after the school's today (no attendance for classes that have not happened)."""
    try:
        return date.fromisoformat(day.strip()) > (today or date.today())
    except ValueError:
        return False


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_sessions(tenant: dict, start: date, only_class_ids: set | None = None, today: date | None = None) -> list[dict]:
    """Sessions in [start, start+6], oldest first. `only_class_ids` narrows to a teacher's classes."""
    today = today or vessel_today(tenant)
    end = start + timedelta(days=6)
    classes = {c["id"]: c for c in get_classes(tenant)
               if only_class_ids is None or c["id"] in only_class_ids}
    found: dict = {}
    for r in get_calendar_sessions(tenant, start.isoformat(), end.isoformat()):
        if r["class_id"] in classes:
            found[(r["class_id"], r["date"])] = r["status"] == "cancelled"
    for cid, cls in classes.items():
        weekday = (cls.get("schedule_day") or "").strip().lower()
        for i in range(7):
            d = start + timedelta(days=i)
            if weekday and d <= today and d.strftime("%A").lower() == weekday:
                found.setdefault((cid, d.isoformat()), False)
    p, db = _p(tenant), _db(tenant)
    out = []
    for (cid, day), cancelled in found.items():
        cls = classes[cid]
        signed = db.execute(f"SELECT COUNT(*) FROM {p}_session_attendees WHERE class_id = ? AND session_date = ?",
                            (cid, day)).fetchone()[0] if _has_attendees(db, p) else 0
        out.append({"class_id": cid, "title": cls.get("name") or "", "time": cls.get("schedule_time") or "",
                    "date": day, "weekday": date.fromisoformat(day).strftime("%a"), "cancelled": cancelled,
                    "signed_up": signed, "marked": len(get_attendance_for_day(tenant, cid, day)),
                    "is_future": date.fromisoformat(day) > today})
    return sorted(out, key=lambda s: (s["date"], s["time"], s["title"]))


def _has_attendees(db, p: str) -> bool:
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                           (f"{p}_session_attendees",)).fetchone())
