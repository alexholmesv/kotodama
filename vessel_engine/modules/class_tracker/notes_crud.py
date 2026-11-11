"""vessel_engine/modules/class_tracker/notes_crud.py — edit/delete + per-class loading for notes.

class_tracker/db.py can create notes (class reflection = one upserted note per session; student
notes = additive log) but could not edit a student note or delete either kind, and nothing loaded a
class's notes for a teacher-facing editor. This module adds exactly that, reusing db.py's
visibility-filtered readers so the visibility rules stay in one place.

Visibility values are the existing ones: 'private' | 'shared'. For a class (session) note, shared =
visible to other staff; for a student note, shared = the student may also read it.
"""
from datetime import datetime, timezone

from database import execute, fetch_one
from vessel_engine.db import _db, _p
from vessel_engine.modules.class_tracker.db import (
    _ensure_class_tracker_schema,
    get_session_notes_for_class,
    get_student_notes_for_class,
)

VISIBILITIES = ("private", "shared")


def get_session_note_row(tenant: dict, note_id: str) -> dict | None:
    """One session (class) note by id, or None."""
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT * FROM {p}_session_notes WHERE id = ?", (note_id,), db=db)
    return dict(row) if row else None


def get_student_note_row(tenant: dict, note_id: str) -> dict | None:
    """One student note by id, or None."""
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT * FROM {p}_student_notes WHERE id = ?", (note_id,), db=db)
    return dict(row) if row else None


def update_student_note(tenant: dict, note_id: str, note_text: str, visibility: str) -> None:
    """Edit a student note's text and/or visibility.

    Raises:
        ValueError: blank text or unknown visibility.
    """
    text = (note_text or "").strip()
    if not text:
        raise ValueError("note_text required")
    if visibility not in VISIBILITIES:
        raise ValueError("visibility must be private or shared")
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(f"UPDATE {p}_student_notes SET note_text = ?, visibility = ? WHERE id = ?",
            (text, visibility, note_id), db=db)


def delete_student_note(tenant: dict, note_id: str) -> None:
    """Hard-delete one student note (notes are the teacher's own writing; no undo window)."""
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(f"DELETE FROM {p}_student_notes WHERE id = ?", (note_id,), db=db)


def delete_session_note(tenant: dict, note_id: str) -> None:
    """Hard-delete one session (class) note. The session row itself is kept."""
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(f"DELETE FROM {p}_session_notes WHERE id = ?", (note_id,), db=db)


def get_class_notes(tenant: dict, class_id: str, session_date: str,
                    viewer_id: str, is_unrestricted: bool) -> dict:
    """Everything the notes editor needs for one class on one date.

    Returns:
        {"session_note": dict|None  (the note for `session_date`),
         "student_notes": {student_id: [note, ...]}  (whole class log, newest first)}
    Each note carries `mine` = viewer wrote it or is unrestricted (may edit/delete).
    Visibility filtering is done by db.py's readers, server-side.
    """
    session_note = None
    for n in get_session_notes_for_class(tenant, class_id, viewer_id, is_unrestricted):
        if n.get("session_date") == session_date:
            session_note = {**n, "mine": is_unrestricted or n.get("teacher_id") == viewer_id}
            break
    by_student: dict = {}
    for n in get_student_notes_for_class(tenant, class_id, viewer_id, is_unrestricted):
        by_student.setdefault(n["student_id"], []).append(
            {**n, "mine": is_unrestricted or n.get("teacher_id") == viewer_id})
    return {"session_note": session_note, "student_notes": by_student}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
