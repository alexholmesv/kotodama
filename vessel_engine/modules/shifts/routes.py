"""Routes for Shifts feature.

All HTTP endpoints for this module are registered here, all gated by
@require_feature('shifts') (added 2026-11-08 — the two page views were
previously auth-only by design, matching their pre-migration behavior, but
that left them reachable by direct URL on any vessel regardless of whether
shifts is enabled in that vessel's Runes. ImprovazApp explicitly drops this
feature; this closes the gap for every vessel, not just that one.)

Covers:
  - GET  /volunteer-shifts        — student-facing page: this student's shifts
  - GET  /backstage/volunteer-shifts — stage manager page: full shift roster
  - POST /api/shift/admin-assign  — assign/clear student on shift (staff only)
  - POST /api/shift/claim         — claim open shift (stage manager only, +20 pts)
  - POST /api/shift/drop          — drop assigned shift (stage manager only, -20 pts)
  - POST /api/shift/respond       — student accept/decline shift (+20 pts on accept)
  - GET /api/shift/my-shifts      — student's requested + accepted shifts
"""

import json

from flask import g, jsonify, request
from database import fetch_one
from shared_backend.services.tenant_service import get_tenant_config
from shared_backend.services.email_service import send_shift_assignment_email
from vessel_engine.auth import require_vessel_auth, require_sm_access
from vessel_engine.context import _build_bigyes_context
from vessel_engine.db import _db, _p, execute, get_client, update_client_extended, log_action
from vessel_engine.modules import require_feature
from vessel_engine.modules.shifts.db import (
    assign_shift,
    respond_shift,
    get_student_shifts,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor, _can_switch_view


# ── Page Views ─────────────────────────────────────────────────────────────
# Ported from vessel_engine/routes_old.py (2026-07-21) — these two page routes
# were dropped during the Phase 2/5 routes decomposition; the API endpoints
# below moved here correctly, but the page views that link to them never did,
# leaving both the student and stage-manager "Volunteer Shifts" nav links 404ing.

@vessel_bp.route('/volunteer-shifts')
@require_vessel_auth
@require_feature('shifts')
def volunteer_shifts():
    """Render the volunteer shifts page for students.

    Only shows shifts explicitly assigned to the current student (status in
    'requested', 'accepted').  All-open shifts are never exposed here — that
    view belongs to the stage manager admin panel.

    Template receives:
        shifts_json  – list of shift dicts grouped by show, scoped to this student.
        sm_email     – stage manager email for the "message SM" flow (str or '').
    """
    person = g.current_person
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    user = dict(client) if client else {'id': '', 'yes_and_points': 0, 'is_volunteer': False}

    # --- Fetch only this student's assigned shifts (requested + accepted) ---
    my_shifts = get_student_shifts(g.tenant, user.get('id', '')) if user.get('id') else []

    # Group by show for display; each entry carries show metadata from the JOIN.
    shows_map: dict = {}
    for s in my_shifts:
        sid = s['show_id']
        if sid not in shows_map:
            shows_map[sid] = {
                'id':    sid,
                'title': s.get('show_title') or '',
                'day':   s.get('day') or '',
                'time':  s.get('time') or '',
                'date':  s.get('date') or '',
                'shifts': [],
            }
        shows_map[sid]['shifts'].append({
            'id':     s['id'],
            'role':   s.get('role') or 'Volunteer',
            'status': s.get('status') or 'requested',  # 'requested' | 'accepted'
        })

    shows_with_shifts = list(shows_map.values())

    # --- Resolve stage manager email for the "message SM" button ---
    sm_row = fetch_one(
        f"SELECT email FROM {p}_clients WHERE identity IN ('manager', 'stage_manager') LIMIT 1",
        db=db,
    )
    sm_email = sm_row['email'] if sm_row else ''

    return render_vessel_template(
        'volunteer_shifts.html',
        user=user,
        student_id=user.get('id', ''),
        shows_json=json.dumps(shows_with_shifts),
        sm_email=sm_email,
        active_page='volunteer_shifts',
    )


@vessel_bp.route('/backstage/volunteer-shifts')
@require_vessel_auth
@require_feature('shifts')
def backstage_volunteer_shifts():
    """Stage manager view: full volunteer shift roster across all shows.

    Unlike the student-facing /volunteer-shifts page (which scopes to the
    logged-in student's own assignments), this view surfaces every show and
    every shift slot so the stage manager can assign, reassign, or clear
    volunteers across the entire season.

    Template receives:
        shows           – all shows ordered by date DESC.
        shifts          – all shift rows, JOIN-resolved with student_name.
        users           – all active clients for the assign modal dropdown.
        roster_json     – JSON-serialised user list for the assign modal.
        active_page     – 'backstage_volunteer_shifts'.
    """
    ctx = _build_bigyes_context(
        g.tenant,
        active_page='backstage_volunteer_shifts',
    )
    # all_shows ordered DESC already; re-order ASC for the roster page so the
    # nearest upcoming show is at the top and stage managers read chronologically.
    ctx['shows'] = sorted(
        ctx['shows'],
        key=lambda s: (s.get('date') or '9999-12-31', s.get('time') or ''),
    )
    return render_vessel_template('backstage_volunteer_shifts.html', **ctx)


# ── Shift Management API Endpoints ────────────────────────────────────────────

@vessel_bp.route('/api/shift/admin-assign', methods=['POST'])
@require_sm_access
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
