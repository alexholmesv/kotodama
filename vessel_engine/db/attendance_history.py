"""One student's own roll-call history (19.8 + 19.11, 2026-11-30, Claude).

One entry per class per day (legacy duplicate rows collapse, the latest mark wins). Rows written before
statuses existed have no present/late/absent note: they were check-ins, so they count as present.
"""
from database import fetch_all
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.attendance_state import STATUSES, ensure_attendance_schema

ABSENT = "absent"


def student_history(tenant: dict, client_id: str) -> list[dict]:
    """[{date, class_id, class_name, status}] for one student, newest day first."""
    ensure_attendance_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT a.class_id, a.notes, COALESCE(a.session_date, date(a.checked_in_at)) AS day, c.name AS class_name "
        f"FROM {p}_attendance a LEFT JOIN {p}_classes c ON c.id = a.class_id "
        f"WHERE a.client_id = ? ORDER BY a.checked_in_at", (client_id,), db=db)
    latest = {}
    for r in rows:
        latest[(r["class_id"], r["day"])] = {
            "date": r["day"], "class_id": r["class_id"] or "", "class_name": r["class_name"] or "",
            "status": r["notes"] if r["notes"] in STATUSES else "present"}
    return sorted(latest.values(), key=lambda e: (e["date"] or "", e["class_name"]), reverse=True)


def sessions_attended(tenant: dict, client_id: str) -> int:
    """Sessions the student was present or late for (absences never count)."""
    return sum(1 for e in student_history(tenant, client_id) if e["status"] != ABSENT)
