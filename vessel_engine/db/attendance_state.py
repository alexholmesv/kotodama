"""vessel_engine/db/attendance_state.py — idempotent roll call (one record per student/class/day).

Why this exists (2026-11-09, "attendance records do not persist on refresh"):
  - record_attendance() only INSERTed, so every click added a row (and a point) — and ABSENT was
    never stored at all, so it vanished on refresh.
  - The roster never read saved state back when the page loaded.
Here a roll-call mark is an UPSERT keyed on (client_id, class_id, session_date), absence is stored
as notes='absent' (the value Class Reports counts), and get_attendance_for_day() lets the page
repaint saved marks. Points: +1 the first time a student counts as present/late for that day,
-1 (never below 0) if that is later changed to absent.
"""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p

STATUSES = ("present", "late", "absent")
_COUNTS = ("present", "late")


def _ensure_session_date(db, p: str) -> None:
    """Additive, idempotent: add attendance.session_date (the roll-call day)."""
    cols = {r["name"] for r in db.execute(f"PRAGMA table_info({p}_attendance)")}
    if "session_date" not in cols:
        db.execute(f"ALTER TABLE {p}_attendance ADD COLUMN session_date TEXT")


def ensure_attendance_schema(tenant: dict) -> None:
    """Public, idempotent: make sure attendance.session_date exists before any read of it."""
    _ensure_session_date(_db(tenant), _p(tenant))


def set_attendance(tenant: dict, client_id: str, class_id: str | None, status: str, day: str) -> dict:
    """Record (or change) one student's status for a class on `day` (YYYY-MM-DD).

    Returns:
        {"status": str, "points_delta": int}
    Raises:
        ValueError: when status is not present|late|absent.
    """
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(STATUSES)}")
    p, db = _p(tenant), _db(tenant)
    _ensure_session_date(db, p)
    # `IS ?` so a NULL class_id matches NULL; legacy rows (no session_date) are adopted by date.
    row = fetch_one(
        f"SELECT id, notes FROM {p}_attendance WHERE client_id = ? AND class_id IS ? "
        f"AND (session_date = ? OR (session_date IS NULL AND date(checked_in_at) = ?)) "
        f"ORDER BY checked_in_at DESC LIMIT 1", (client_id, class_id, day, day), db=db)
    was_counted = bool(row) and (row["notes"] in _COUNTS)
    now_counted = status in _COUNTS
    if row:
        execute(f"UPDATE {p}_attendance SET notes = ?, session_date = ? WHERE id = ?",
                (status, day, row["id"]), db=db)
    else:
        execute(f"INSERT INTO {p}_attendance (id, client_id, class_id, notes, session_date) "
                f"VALUES (?, ?, ?, ?, ?)", (str(uuid.uuid4()), client_id, class_id, status, day), db=db)
    delta = int(now_counted) - int(was_counted)
    if delta > 0:
        execute(f"UPDATE {p}_clients SET points = COALESCE(points, 0) + 1 WHERE id = ?", (client_id,), db=db)
    elif delta < 0:
        execute(f"UPDATE {p}_clients SET points = MAX(COALESCE(points, 0) - 1, 0) WHERE id = ?",
                (client_id,), db=db)
    if now_counted:
        from vessel_engine.modules.showcases.hook import after_roll_call  # lazy: module is optional
        after_roll_call(tenant, client_id, class_id, day)
        from vessel_engine.modules.trophy_scheme.hook import after_roll_call as trophies_after_roll_call
        trophies_after_roll_call(tenant, client_id)  # after showcases: the Showcase Trio award must exist first
    return {"status": status, "points_delta": delta}


def get_attendance_for_day(tenant: dict, class_id: str, day: str) -> dict:
    """Map client_id -> status for a class on `day`. Empty dict when nothing is recorded."""
    p, db = _p(tenant), _db(tenant)
    _ensure_session_date(db, p)
    rows = fetch_all(
        f"SELECT client_id, notes FROM {p}_attendance WHERE class_id = ? "
        f"AND (session_date = ? OR (session_date IS NULL AND date(checked_in_at) = ?)) "
        f"ORDER BY checked_in_at", (class_id, day, day), db=db)
    # ORDER BY ascending: if legacy duplicates exist, the latest mark wins.
    return {r["client_id"]: r["notes"] for r in rows if r["notes"] in STATUSES}
