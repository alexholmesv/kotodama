"""Attendance page API: one row per class instance, per week (owner, 2026-11-12).

  GET  /api/attendance-sheet/week?start=YYYY-MM-DD   -> {week_start, week_end, prev, next (null on the current week), today, sessions}
  Weeks after the current one are not served (clamped to this week); future days cannot be marked.
  POST /api/attendance-sheet/bulk  {class_id, date, student_ids, status}   (e.g. mark everyone present)

Teachers see and mark only their own classes; Stage Managers and owners see all. Single marks and the
roster itself reuse POST /api/attendance and GET /api/class/<id>/summary.
"""
from datetime import date, timedelta

from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, get_class
from vessel_engine.db.attendance_state import STATUSES, set_attendance
from vessel_engine.db.attendance_week import FUTURE_DAY, is_future_day, monday_of, week_sessions
from vessel_engine.modules.class_tracker.routes import _is_staff, _teacher_owns_class
from vessel_engine.modules.class_tracker.session_dates import NOT_A_SESSION, is_real_session
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor
from vessel_engine.db import log_action
from vessel_engine.vessel_clock import vessel_today


def _my_class_ids():
    """None = all classes (Stage Manager / owner); a set of ids for a teacher."""
    identity = g.current_identity or {}
    if identity.get('is_owner') or (identity.get('identity_type') or '').lower() == 'stage_manager':
        return None
    from vessel_engine.db import get_classes
    return {c['id'] for c in get_classes(g.tenant) if _teacher_owns_class(c['id'])}


@vessel_bp.route('/api/attendance-sheet/week', methods=['GET'])
@require_vessel_auth
def api_attendance_week():
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    today = vessel_today(g.tenant)
    try:
        asked = date.fromisoformat((request.args.get('start') or today.isoformat()).strip())
    except ValueError:
        return jsonify({"ok": False, "error": "start must be YYYY-MM-DD"}), 400
    this_monday = monday_of(today)
    start = min(monday_of(asked), this_monday)   # no weeks after the current one
    return jsonify({"ok": True, "week_start": start.isoformat(), "week_end": (start + timedelta(days=6)).isoformat(),
                    "prev": (start - timedelta(days=7)).isoformat(), "next": (start + timedelta(days=7)).isoformat() if start < this_monday else None,
                    "today": today.isoformat(),
                    "sessions": week_sessions(g.tenant, start, _my_class_ids(), today)})


@vessel_bp.route('/api/attendance-sheet/bulk', methods=['POST'])
@require_vessel_auth
def api_attendance_bulk():
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    d = request.get_json(silent=True) or {}
    class_id, day, status = (d.get('class_id') or '').strip(), (d.get('date') or '').strip(), (d.get('status') or 'present').strip()
    ids = [str(i) for i in (d.get('student_ids') or []) if i]
    if not class_id or not ids or status not in STATUSES:
        return jsonify({"ok": False, "error": "class_id, student_ids and a valid status are required"}), 400
    cls = get_class(g.tenant, class_id)
    if not cls or cls.get('deleted_at'):
        return jsonify({"ok": False, "error": "Class not found."}), 404
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403
    if is_future_day(day, vessel_today(g.tenant)):
        return jsonify({"ok": False, "error": FUTURE_DAY}), 400
    if not is_real_session(g.tenant, class_id, day):
        return jsonify({"ok": False, "error": NOT_A_SESSION}), 400
    p, db = _p(g.tenant), _db(g.tenant)
    known = {r[0] for r in db.execute(f"SELECT id FROM {p}_clients WHERE id IN ({','.join('?' * len(ids))})", ids)}
    for sid in ids:
        if sid in known:
            set_attendance(g.tenant, sid, class_id, status, day)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'attendance_bulk_marked',
               f'{len(known)} marked {status} in class {class_id} ({day})', request.remote_addr)
    return jsonify({"ok": True, "marked": len(known), "status": status})
