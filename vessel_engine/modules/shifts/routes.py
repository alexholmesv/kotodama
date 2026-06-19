"""Routes for Shifts feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('shifts') decorator.

Covers:
  - POST /api/shift/admin-assign  — assign/clear student on shift (staff only)
  - POST /api/shift/claim         — claim open shift (stage manager only, +20 pts)
  - POST /api/shift/drop          — drop assigned shift (stage manager only, -20 pts)
  - POST /api/shift/respond       — student accept/decline shift (+20 pts on accept)
  - GET /api/shift/my-shifts      — student's requested + accepted shifts
"""

from flask import g, jsonify, request
from database import fetch_one
from shared_backend.services.tenant_service import get_tenant_config
from shared_backend.services.email_service import send_shift_assignment_email
from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, execute, get_client, update_client_extended, log_action
from vessel_engine.modules import require_feature
from vessel_engine.modules.shifts.db import (
    assign_shift,
    respond_shift,
    get_student_shifts,
)
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor, _can_switch_view


# ── Shift Management API Endpoints ────────────────────────────────────────────

@vessel_bp.route('/api/shift/admin-assign', methods=['POST'])
@require_vessel_auth
@require_feature('shifts')
def api_shift_admin_assign():
    """Assign (or clear) a student on a volunteer shift.

    Dispatches a transactional email when assigning (not when clearing).

    Expects JSON: {shift_id, student_id}.
    """
    data       = request.get_json(silent=True) or {}
    shift_id   = (data.get('shift_id') or '').strip()
    student_id = (data.get('student_id') or '').strip() or None
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400

    ok = assign_shift(g.tenant, shift_id, student_id)
    if not ok:
        return jsonify({"ok": False, "error": "Shift not found."}), 404

    if student_id:
        try:
            student   = get_client(g.tenant, student_id)
            shift_row = next(
                (s for s in get_student_shifts(g.tenant, student_id) if s['id'] == shift_id),
                None,
            )
            if student and shift_row and student.get('email'):
                vessel_config = get_tenant_config(g.tenant)
                profile_url   = request.host_url.rstrip('/') + '/profile'
                send_shift_assignment_email(
                    to_email     = student['email'],
                    student_name = student.get('full_name') or student.get('name', 'there'),
                    tenant_name  = g.tenant.get('name', 'Theatre'),
                    show_title   = shift_row.get('show_title', ''),
                    shift_role   = shift_row.get('role', ''),
                    show_date    = shift_row.get('date', ''),
                    show_time    = shift_row.get('time', ''),
                    profile_url  = profile_url,
                    vessel_config= vessel_config,
                )
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                "[api_shift_admin_assign] Email dispatch failed: %s", exc
            )

    return jsonify({"ok": True})


@vessel_bp.route('/api/shift/claim', methods=['POST'])
@require_vessel_auth
@require_feature('shifts')
def api_shift_claim():
    """Claim an open volunteer shift (stage manager / owner only).

    Expects JSON: {shift_id, student_id}.
    Awards 20 points to the student on success.
    """
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can assign volunteer shifts."}), 403

    data       = request.get_json(silent=True) or {}
    shift_id   = (data.get('shift_id') or '').strip()
    student_id = (data.get('student_id') or '').strip() or None
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    ok = assign_shift(g.tenant, shift_id, student_id)
    new_balance = 0
    if ok:
        update_client_extended(g.tenant, student_id, points=None)
        row = fetch_one(
            f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?",
            (student_id,), db=db
        )
        current     = row['pts'] if row else 0
        new_balance = current + 20
        execute(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (new_balance, student_id), db=db)
    else:
        row         = fetch_one(
            f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?",
            (student_id,), db=db
        ) if student_id else None
        new_balance = row['pts'] if row else 0
    return jsonify({"ok": ok, "new_balance": new_balance})


@vessel_bp.route('/api/shift/drop', methods=['POST'])
@require_vessel_auth
@require_feature('shifts')
def api_shift_drop():
    """Drop (unassign) a volunteer shift (stage manager / owner only).

    Deducts 20 points from the student who was holding the shift.

    Expects JSON: {shift_id}.
    """
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can unassign volunteer shifts."}), 403

    data     = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    shift_row        = fetch_one(
        f"SELECT student_id FROM {p}_volunteer_shifts WHERE id = ?", (shift_id,), db=db
    )
    dropped_student  = shift_row['student_id'] if shift_row else None
    ok               = assign_shift(g.tenant, shift_id, None)
    new_balance      = 0
    if dropped_student and ok:
        row         = fetch_one(
            f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?",
            (dropped_student,), db=db
        )
        new_balance = max(0, (row['pts'] if row else 0) - 20)
        execute(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (new_balance, dropped_student), db=db)
    return jsonify({"ok": ok, "new_balance": new_balance})


@vessel_bp.route('/api/shift/respond', methods=['POST'])
@require_vessel_auth
@require_feature('shifts')
def api_shift_respond():
    """Student accepts or declines a requested volunteer shift assignment.

    Expects JSON: {shift_id, status: 'accepted'|'declined'}.
    Awards 20 points on 'accepted'.
    """
    data     = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    status   = (data.get('status') or '').strip()
    if not shift_id or status not in ('accepted', 'declined'):
        return jsonify({"ok": False, "error": "shift_id and status (accepted|declined) required"}), 400

    person = g.current_person
    p, db  = _p(g.tenant), _db(g.tenant)
    client = fetch_one(
        f"SELECT id, COALESCE(points,0) AS pts FROM {p}_clients WHERE email = ?",
        (person['email'],), db=db
    )
    if not client:
        return jsonify({"ok": False, "error": "No client record found."}), 400

    ok = respond_shift(g.tenant, shift_id, client['id'], status)
    if not ok:
        return jsonify({"ok": False, "error": "Shift not found, not assigned to you, or not in requested status."}), 400

    new_balance = client['pts']
    if status == 'accepted':
        new_balance = client['pts'] + 20
        execute(f"UPDATE {p}_clients SET points = ? WHERE id = ?",
               (new_balance, client['id']), db=db)

    return jsonify({"ok": True, "new_balance": new_balance, "status": status})


@vessel_bp.route('/api/shift/my-shifts', methods=['GET'])
@require_vessel_auth
@require_feature('shifts')
def api_shift_my_shifts():
    """Return all shifts assigned to the current student (requested + accepted)."""
    person = g.current_person
    p, db  = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT id FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    if not client:
        return jsonify({"ok": True, "shifts": []})
    return jsonify({"ok": True, "shifts": get_student_shifts(g.tenant, client['id'])})
