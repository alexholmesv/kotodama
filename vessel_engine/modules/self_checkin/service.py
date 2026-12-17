"""Self check-in rules: the window, the class code, and the check-in itself."""
import json
import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.self_checkin import config as cfg
from vessel_engine.modules.self_checkin import db as cdb

# Refusal codes (the UI turns each into improv-voice copy).
NOT_AVAILABLE, NO_SESSION, TOO_EARLY, TOO_LATE = "not_available", "no_session_today", "too_early", "too_late"
WRONG_CODE, LOCKED, ALREADY, MARKED_ABSENT = "wrong_code", "locked", "already_checked_in", "marked_absent"


class CheckInError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def now_local(now: datetime | None = None) -> datetime:
    """Current time in the school's timezone (tests pass `now`)."""
    tz = ZoneInfo(cfg.TIMEZONE)
    return now.astimezone(tz) if now else datetime.now(tz)


def class_start(schedule_time: str, day: str) -> datetime | None:
    """The class's start on `day` in the school's timezone, or None when it has no usable start time."""
    try:
        hh, mm = (schedule_time or "").strip().split(":")[:2]
        return datetime.combine(date.fromisoformat(day), datetime.min.time()).replace(
            hour=int(hh), minute=int(mm), tzinfo=ZoneInfo(cfg.TIMEZONE))
    except (ValueError, AttributeError):
        return None


def window(schedule_time: str, day: str) -> tuple[datetime, datetime] | None:
    """(opens, closes) of student check-in for a class on `day`, or None when the class has no usable start time."""
    start = class_start(schedule_time, day)
    if start is None:
        return None
    end = start + timedelta(minutes=cfg.CLASS_MINUTES)
    return start - timedelta(minutes=cfg.WINDOW_BEFORE_MINUTES), end + timedelta(minutes=cfg.WINDOW_AFTER_MINUTES)


def normalize(code: str | None) -> str:
    """What a typed code is compared on: letters and digits only, upper case ("yes-and " == "YES AND")."""
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def vessel_words(tenant: dict) -> tuple[str, ...]:
    """The vessel's own code words (`instances/<vessel>/checkin_words.json`, {"words": [...]}), or () when it ships
    none. The words belong to the vessel, never to the engine (ImprovazApp: improv words)."""
    from flask import current_app
    slug = tenant.get("vessel_slug") or tenant.get("slug")
    path = os.path.join(current_app.root_path, current_app.config.get("INSTANCES_DIR", "instances"), slug,
                        cfg.WORDS_FILENAME)
    if not os.path.isfile(path):
        return ()
    return _read_words(path, os.path.getmtime(path))


@lru_cache(maxsize=16)
def _read_words(path: str, _mtime: float) -> tuple[str, ...]:
    """Parsed once per file version (the mtime is part of the cache key, so an edit is picked up)."""
    with open(path, encoding="utf-8") as fh:
        return tuple(w for w in json.load(fh).get("words", []) if normalize(w))


def _fresh_code(tenant: dict, day: str) -> str:
    """A random word from the vessel's list not handed out (to any class) within NO_REPEAT_DAYS of `day`; if every
    word was used that recently, the one whose last use is oldest. A vessel without a list gets 4 random digits."""
    words = vessel_words(tenant)
    if not words:
        return "".join(str(secrets.randbelow(10)) for _ in range(cfg.DIGITS))
    since = (date.fromisoformat(day) - timedelta(days=cfg.NO_REPEAT_DAYS)).isoformat()
    recent = {normalize(r["code"]) for r in cdb.codes_used_since(tenant, since)}
    pool = [w for w in words if normalize(w) not in recent]
    if pool:
        return secrets.choice(pool)
    last = {normalize(c): d for c, d in cdb.last_use_of_all(tenant).items()}
    return min(words, key=lambda w: last.get(normalize(w), ""))


def get_or_create_code(tenant: dict, class_id: str, day: str) -> str:
    """The code for this class day (made on first ask, then stable all day)."""
    cdb.ensure_schema(tenant)
    return cdb.get_code(tenant, class_id, day) or cdb.put_code(tenant, class_id, day, _fresh_code(tenant, day))


def staff_codes(tenant: dict, visible, teaches, now: datetime | None = None) -> list[dict]:
    """Today's classes for a staff dashboard, until student check-in closes.

    `visible(class_row)` says whether this staff member may see the class's code, `teaches(class_row)` whether
    they teach it (those come first). The code is included from STAFF_PREVIEW_MINUTES before the start; before
    that the entry only says when it will appear. `state`: later (no code yet), staff_only (code shown, students
    cannot use it yet), open (students can check in now).
    """
    from vessel_engine.modules.class_tracker.session_dates import is_real_session
    local = now_local(now)
    day = local.date().isoformat()
    out = []
    for r in fetch_all(f"SELECT * FROM {_p(tenant)}_classes ORDER BY schedule_time, name", db=_db(tenant)):
        if not _is_running(r) or not visible(r):
            continue
        start, w = class_start(r["schedule_time"], day), window(r["schedule_time"], day)
        if not w or local > w[1] or not is_real_session(tenant, r["id"], day):
            continue
        shows_at = start - timedelta(minutes=cfg.STAFF_PREVIEW_MINUTES)
        state = "later" if local < shows_at else ("staff_only" if local < w[0] else "open")
        out.append({"class_id": r["id"], "name": r["name"], "time": r["schedule_time"], "date": day,
                    "mine": bool(teaches(r)), "state": state,
                    "code": None if state == "later" else get_or_create_code(tenant, r["id"], day),
                    "shows_at": shows_at.isoformat(), "opens_at": w[0].isoformat(), "closes_at": w[1].isoformat()})
    return sorted(out, key=lambda c: not c["mine"])


def _is_running(cls: dict) -> bool:
    """Active and not deleted (the columns are added lazily, so a missing one means yes)."""
    return not cls.get("deleted_at") and cls.get("is_active", 1) != 0


def _active_student(tenant: dict, client_id: str) -> bool:
    row = fetch_one(f"SELECT is_active FROM {_p(tenant)}_clients WHERE id = ?", (client_id,), db=_db(tenant))
    return bool(row) and row["is_active"] != 0


def _class_row(tenant: dict, class_id: str) -> dict | None:
    row = fetch_one(f"SELECT * FROM {_p(tenant)}_classes WHERE id = ?", (class_id,), db=_db(tenant))
    return row if row and _is_running(row) else None


def open_classes(tenant: dict, client_id: str, now: datetime | None = None) -> list[dict]:
    """Classes with a session today whose check-in window is open now: the student's own first, then the
    ones they could walk in to (`walk_in` True)."""
    from vessel_engine.db.attendance_state import get_attendance_for_day
    from vessel_engine.modules.class_tracker.session_dates import is_real_session
    local = now_local(now)
    day = local.date().isoformat()
    mine = {r["class_id"] for r in fetch_all(
        f"SELECT class_id FROM {_p(tenant)}_enrollments WHERE client_id = ?", (client_id,), db=_db(tenant))}
    rows = [r for r in fetch_all(f"SELECT * FROM {_p(tenant)}_classes ORDER BY schedule_time, name",
                                 db=_db(tenant)) if _is_running(r)]
    out = []
    for r in rows:
        w = window(r["schedule_time"], day)
        if not w or not (w[0] <= local <= w[1]) or not is_real_session(tenant, r["id"], day):
            continue
        out.append({"class_id": r["id"], "name": r["name"], "time": r["schedule_time"], "date": day,
                    "status": get_attendance_for_day(tenant, r["id"], day).get(client_id),
                    "walk_in": r["id"] not in mine})
    return sorted(out, key=lambda c: c["walk_in"])


def check_in(tenant: dict, client_id: str, class_id: str, code: str, ip: str | None = None,
             now: datetime | None = None) -> dict:
    """Mark the student present for today's class if every rule holds. Raises CheckInError otherwise.
    Enrolment is not required: a walk-in counts for that session only and does not enrol them.

    Returns {"class_id", "date", "points_delta", "front_row": bool}.
    """
    from vessel_engine.db.attendance_state import get_attendance_for_day, set_attendance
    from vessel_engine.modules.class_tracker.session_dates import is_real_session
    cdb.ensure_schema(tenant)
    local = now_local(now)
    day = local.date().isoformat()
    cls = _class_row(tenant, class_id)
    if not cls or not _active_student(tenant, client_id):
        raise CheckInError(NOT_AVAILABLE, "That class is not open to you.")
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
    if not secrets.compare_digest(normalize(code), normalize(expected)):
        left = cfg.MAX_WRONG_CODES - cdb.add_wrong(tenant, client_id, class_id, day)
        raise CheckInError(WRONG_CODE, "That code is not right.", tries_left=max(left, 0))
    result = set_attendance(tenant, client_id, class_id, "present", day)
    cdb.record_self_checkin(tenant, client_id, class_id, day, ip)
    return {"class_id": class_id, "date": day, "points_delta": result["points_delta"],
            "front_row": _front_row(tenant, client_id, class_id, day, cls["name"])}


def _front_row(tenant: dict, client_id: str, class_id: str, day: str, class_name: str) -> bool:
    """An exclusive trophy must never break a check-in (it also decides who qualifies: not walk-ins)."""
    try:
        from vessel_engine.modules.trophy_scheme.exclusive import on_self_checkin
        return bool(on_self_checkin(tenant, client_id, class_id, day, class_name))
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).exception("self_checkin: Front Row failed for client=%s", client_id)
        return False
