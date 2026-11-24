"""Self check-in rules: the window, the class code, and the check-in itself."""
import secrets
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.self_checkin import config as cfg
from vessel_engine.modules.self_checkin import db as cdb

# Refusal codes (the UI turns each into improv-voice copy).
NOT_ENROLLED, NO_SESSION, TOO_EARLY, TOO_LATE = "not_enrolled", "no_session_today", "too_early", "too_late"
WRONG_CODE, LOCKED, ALREADY, MARKED_ABSENT = "wrong_code", "locked", "already_checked_in", "marked_absent"


class CheckInError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def now_local(now: datetime | None = None) -> datetime:
    """Current time in the school's timezone (tests pass `now`)."""
    tz = ZoneInfo(cfg.TIMEZONE)
    return now.astimezone(tz) if now else datetime.now(tz)


def window(schedule_time: str, day: str) -> tuple[datetime, datetime] | None:
    """(opens, closes) for a class on `day`, or None when the class has no usable start time."""
    try:
        hh, mm = (schedule_time or "").strip().split(":")[:2]
        start = datetime.combine(date.fromisoformat(day), datetime.min.time()).replace(
            hour=int(hh), minute=int(mm), tzinfo=ZoneInfo(cfg.TIMEZONE))
    except (ValueError, AttributeError):
        return None
    end = start + timedelta(minutes=cfg.CLASS_MINUTES)
    return start - timedelta(minutes=cfg.WINDOW_BEFORE_MINUTES), end + timedelta(minutes=cfg.WINDOW_AFTER_MINUTES)


def get_or_create_code(tenant: dict, class_id: str, day: str) -> str:
    """The 4-digit code for this class day (made on first ask, then stable all day)."""
    cdb.ensure_schema(tenant)
    return cdb.get_code(tenant, class_id, day) or cdb.put_code(
        tenant, class_id, day, "".join(str(secrets.randbelow(10)) for _ in range(cfg.CODE_LENGTH)))


def _class_row(tenant: dict, class_id: str) -> dict | None:
    row = fetch_one(f"SELECT * FROM {_p(tenant)}_classes WHERE id = ?", (class_id,), db=_db(tenant))
    return None if not row or row.get("deleted_at") else row   # deleted_at only exists once a class was ever deleted


def open_classes(tenant: dict, client_id: str, now: datetime | None = None) -> list[dict]:
    """Classes this student is enrolled in that have a session today and are inside their check-in window now."""
    from vessel_engine.db.attendance_state import get_attendance_for_day
    from vessel_engine.modules.class_tracker.session_dates import is_real_session
    local = now_local(now)
    day = local.date().isoformat()
    rows = [r for r in fetch_all(f"SELECT c.* FROM {_p(tenant)}_enrollments e "
                                 f"JOIN {_p(tenant)}_classes c ON c.id = e.class_id "
                                 f"WHERE e.client_id = ?", (client_id,), db=_db(tenant)) if not r.get("deleted_at")]
    out = []
    for r in rows:
        w = window(r["schedule_time"], day)
        if not w or not (w[0] <= local <= w[1]) or not is_real_session(tenant, r["id"], day):
            continue
        out.append({"class_id": r["id"], "name": r["name"], "time": r["schedule_time"], "date": day,
                    "status": get_attendance_for_day(tenant, r["id"], day).get(client_id)})
    return out


def check_in(tenant: dict, client_id: str, class_id: str, code: str, ip: str | None = None,
             now: datetime | None = None) -> dict:
    """Mark the student present for today's class if every rule holds. Raises CheckInError otherwise.

    Returns {"class_id", "date", "points_delta", "front_row": bool}.
    """
    from vessel_engine.db.attendance_state import get_attendance_for_day, set_attendance
    from vessel_engine.db.schedule import get_enrolled_members_for_class
    from vessel_engine.modules.class_tracker.session_dates import is_real_session
    cdb.ensure_schema(tenant)
    local = now_local(now)
    day = local.date().isoformat()
    cls = _class_row(tenant, class_id)
    if not cls or client_id not in {m["id"] for m in get_enrolled_members_for_class(tenant, class_id)}:
        raise CheckInError(NOT_ENROLLED, "You are not enrolled in that class.")
    if not is_real_session(tenant, class_id, day):
        raise CheckInError(NO_SESSION, "That class has no session today.")
    w = window(cls["schedule_time"], day)
    if not w:
        raise CheckInError(NO_SESSION, "That class has no start time, so check-in is closed.")
    if local < w[0]:
        raise CheckInError(TOO_EARLY, "Check-in is not open yet.", opens_at=w[0].isoformat())
    if local > w[1]:
        raise CheckInError(TOO_LATE, "Check-in has closed for this class.")
    current = get_attendance_for_day(tenant, class_id, day).get(client_id)
    if current in ("present", "late"):
        raise CheckInError(ALREADY, "You are already checked in.")
    if current == "absent":
        raise CheckInError(MARKED_ABSENT, "A teacher marked you absent. Ask them to change it.")
    if cdb.wrong_count(tenant, client_id, class_id, day) >= cfg.MAX_WRONG_CODES:
        raise CheckInError(LOCKED, "Too many wrong codes. Ask your teacher to check you in.")
    expected = get_or_create_code(tenant, class_id, day)
    if not secrets.compare_digest((code or "").strip(), expected):
        left = cfg.MAX_WRONG_CODES - cdb.add_wrong(tenant, client_id, class_id, day)
        raise CheckInError(WRONG_CODE, "That code is not right.", tries_left=max(left, 0))
    result = set_attendance(tenant, client_id, class_id, "present", day)
    cdb.record_self_checkin(tenant, client_id, class_id, day, ip)
    front_row = False
    try:  # an exclusive trophy must never break a check-in
        from vessel_engine.modules.trophy_scheme.exclusive import on_self_checkin
        front_row = bool(on_self_checkin(tenant, client_id, class_id, day, cls["name"]))
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).exception("self_checkin: Front Row failed for client=%s", client_id)
    return {"class_id": class_id, "date": day, "points_delta": result["points_delta"], "front_row": front_row}
