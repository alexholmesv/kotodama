"""Who may read or write attendance (19.7, 2026-11-30, Claude).

Students never use the staff attendance endpoints: they check themselves in with the class code
(modules/self_checkin). Teachers act on their own classes only; stage managers, managers and owners on all.
"""
from flask import g

from vessel_engine.modules.class_tracker.routes import _teacher_owns_class

STAFF_IDENTITIES = frozenset({"owner", "stage_manager", "manager", "teacher", "trainer"})
STAFF_ONLY = "Staff only."
NOT_YOUR_CLASS = "Not your class."


def _identity_type() -> str:
    return ((g.current_identity or {}).get("identity_type") or "").strip().lower()


def is_attendance_staff() -> bool:
    return bool((g.current_identity or {}).get("is_owner")) or _identity_type() in STAFF_IDENTITIES


def attendance_refusal(class_id: str | None) -> str | None:
    """Why the signed-in person may not touch this class's attendance, or None when they may."""
    if not is_attendance_staff():
        return STAFF_ONLY
    if (g.current_identity or {}).get("is_owner") or _identity_type() != "teacher":
        return None
    if not class_id or not _teacher_owns_class(class_id):
        return NOT_YOUR_CLASS
    return None
