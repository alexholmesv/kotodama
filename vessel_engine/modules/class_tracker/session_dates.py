"""Which dates count as a real session of a class (so notes and attendance never invent one)."""
from datetime import date

from database import fetch_one
from vessel_engine.db import _db, _p
from vessel_engine.vessel_clock import vessel_today

NOT_A_SESSION = "That date is not a session of this class."


def is_real_session(tenant: dict, class_id: str, day: str | None) -> bool:
    """True if `day` (ISO date, default today) is a real, non-cancelled session of the class.

    A session row for the date counts (unless cancelled on Meetup). With no row for that date,
    a past or present date on the class's own weekday counts too (the weekly pattern), so last
    Wednesday is fine for a Wednesday class even though the sync only stores upcoming dates.
    A Monday for a Saturday class never counts.
    """
    today = vessel_today(tenant)
    try:
        d = date.fromisoformat((day or today.isoformat()).strip())
    except ValueError:
        return False
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema  # lazy: circular import
    _ensure_class_tracker_schema(tenant)  # a new vessel may take attendance before any note exists
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT status FROM {p}_class_sessions WHERE class_id = ? AND session_date = ?",
                    (class_id, d.isoformat()), db=db)
    if row:
        return row['status'] != 'cancelled'
    cls = fetch_one(f"SELECT schedule_day FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    weekday = ((cls or {}).get('schedule_day') or '').strip().lower()
    return bool(weekday) and d <= today and d.strftime('%A').lower() == weekday
