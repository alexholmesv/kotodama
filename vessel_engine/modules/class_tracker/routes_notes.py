"""Routes for editing/deleting class + student notes (class_tracker module).

  GET  /api/class-tracker/class-notes?class_id=&date=   — class note for the date + student note logs
  POST /api/class-tracker/session-note/<id>/delete       — delete a class note
  POST /api/class-tracker/student-note/<id>/update       — edit a student note (text, visibility)
  POST /api/class-tracker/student-note/<id>/delete       — delete a student note

Creating a class note (upsert) and adding a student note already exist in routes.py. Rules match
that file: staff only; a plain teacher acts only on classes they instruct; and a note can be
edited/deleted only by its author, or by a stage manager / owner.
"""
from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import log_action
from vessel_engine.modules import require_feature
from vessel_engine.modules.class_tracker.notes_crud import (
    delete_session_note,
    delete_student_note,
    get_class_notes,
    get_session_note_row,
    get_student_note_row,
    update_student_note,
)
from vessel_engine.modules.class_tracker.routes import _is_staff, _teacher_owns_class
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


def _unrestricted() -> bool:
    identity = g.current_identity or {}
    return bool(identity.get('is_owner')) or (identity.get('identity_type') or '').lower() == 'stage_manager'


def _may_modify(note: dict | None) -> bool:
    """Author, stage manager or owner."""
    return bool(note) and (_unrestricted() or note.get('teacher_id') == (g.current_person or {}).get('id'))


@vessel_bp.route('/api/class-tracker/class-notes', methods=['GET'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_class_notes():
    """Class note for one date plus the student-note log for a class (visibility-filtered)."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    class_id = (request.args.get('class_id') or '').strip()
    date_str = (request.args.get('date') or '').strip()
    if not class_id or not date_str:
        return jsonify({"ok": False, "error": "class_id and date required"}), 400
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403
    viewer_id = (g.current_person or {}).get('id')
    data = get_class_notes(g.tenant, class_id, date_str, viewer_id, _unrestricted())
    return jsonify({"ok": True, **data})


@vessel_bp.route('/api/class-tracker/session-note/<note_id>/delete', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_session_note_delete(note_id):
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    note = get_session_note_row(g.tenant, note_id)
    if not note:
        return jsonify({"ok": False, "error": "Note not found."}), 404
    if not _may_modify(note):
        return jsonify({"ok": False, "error": "Only the author can delete this note."}), 403
    delete_session_note(g.tenant, note_id)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'session_note_deleted', f'Class note {note_id} deleted', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class-tracker/student-note/<note_id>/update', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_student_note_update(note_id):
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    note = get_student_note_row(g.tenant, note_id)
    if not note:
        return jsonify({"ok": False, "error": "Note not found."}), 404
    if not _may_modify(note):
        return jsonify({"ok": False, "error": "Only the author can edit this note."}), 403
    data = request.get_json(silent=True) or {}
    try:
        update_student_note(g.tenant, note_id, data.get('note_text'),
                            (data.get('visibility') or note.get('visibility') or 'private').strip())
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'student_note_updated', f'Student note {note_id} updated', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class-tracker/student-note/<note_id>/delete', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_student_note_delete(note_id):
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    note = get_student_note_row(g.tenant, note_id)
    if not note:
        return jsonify({"ok": False, "error": "Note not found."}), 404
    if not _may_modify(note):
        return jsonify({"ok": False, "error": "Only the author can delete this note."}), 403
    delete_student_note(g.tenant, note_id)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'student_note_deleted', f'Student note {note_id} deleted', request.remote_addr)
    return jsonify({"ok": True})
