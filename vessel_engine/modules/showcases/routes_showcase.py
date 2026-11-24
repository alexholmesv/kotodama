"""Routes for a unit's showcase: date/venue, sign-ups, overrides, and the student's own cards.

Gated by @require_feature('showcases'). Staff read; only stage managers and owners change
things. Students (anyone with a client record) see their own cards and sign up / withdraw.

  - GET  /api/showcase-units/<id>/overview        — showcase, counts, students (staff)
  - POST /api/showcase-units/<id>/showcase        — {show_date, venue, notes}
  - POST /api/showcase-units/<id>/signups/close   — {closed: bool}
  - POST /api/showcase-units/<id>/signups/remove  — {client_id}: staff take a student off the list
  - POST /api/showcase-units/<id>/override        — {client_id, enabled: bool}
  - GET  /api/my/showcases                        — the signed-in student's cards
  - POST /api/showcase-units/<id>/signup | /withdraw  — as the signed-in student
"""
from flask import g, jsonify, request

from database import fetch_one
from vessel_engine.auth import require_sm_access, require_vessel_auth
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules import require_feature
from vessel_engine.modules.showcases import signup_service
from vessel_engine.modules.showcases.overview import my_showcase_overview, unit_overview
from vessel_engine.modules.showcases.routes import _audit, _failure, _is_staff
from vessel_engine.modules.showcases.showcase_db import (
    remove_signup, save_showcase, set_signups_closed)
from vessel_engine.modules.showcases.validation import ShowcaseUnitError
from vessel_engine.routes import vessel_bp


def _my_client_id() -> str:
    """The signed-in person's client id, or '' when they have no client record."""
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE email = ?",
                    ((g.current_person or {}).get("email") or "",), db=_db(g.tenant))
    return (row or {}).get("id", "")


def _ok(**extra):
    return jsonify({"ok": True, **extra})


# ── Staff ────────────────────────────────────────────────────────────────────
@vessel_bp.route("/api/showcase-units/<unit_id>/overview", methods=["GET"])
@require_vessel_auth
@require_feature("showcases")
def api_showcase_overview(unit_id):
    """Showcase details, status counts and every student's progress. Staff only."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    try:
        return _ok(**unit_overview(g.tenant, unit_id))
    except ShowcaseUnitError as error:
        return _failure(error)


@vessel_bp.route("/api/showcase-units/<unit_id>/showcase", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_save(unit_id):
    """Set the showcase date (blank = TBA), venue and notes."""
    body = request.get_json(silent=True) or {}
    try:
        unit_overview(g.tenant, unit_id)  # 404 for an unknown unit
        showcase = save_showcase(g.tenant, unit_id, body.get("show_date"), body.get("venue"), body.get("notes"))
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.showcase_save", f"unit={unit_id} date={showcase['show_date'] or 'TBA'}")
    return _ok(showcase=showcase)


@vessel_bp.route("/api/showcase-units/<unit_id>/signups/close", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_close(unit_id):
    """Close or reopen sign-ups. Students already signed up stay on the list."""
    closed = (request.get_json(silent=True) or {}).get("closed")
    if not isinstance(closed, bool):
        return jsonify({"ok": False, "error": "'closed' must be true or false."}), 400
    try:
        unit_overview(g.tenant, unit_id)
        showcase = set_signups_closed(g.tenant, unit_id, closed)
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.signups_close", f"unit={unit_id} closed={closed}")
    return _ok(showcase=showcase)


@vessel_bp.route("/api/showcase-units/<unit_id>/signups/remove", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_signup_remove(unit_id):
    """Take a student off the list (works after sign-ups closed)."""
    client_id = ((request.get_json(silent=True) or {}).get("client_id") or "").strip()
    if not client_id:
        return jsonify({"ok": False, "error": "client_id required."}), 400
    removed = remove_signup(g.tenant, unit_id, client_id)
    _audit("showcases.signup_removed", f"unit={unit_id} client={client_id}")
    return _ok(removed=removed)


@vessel_bp.route("/api/showcase-units/<unit_id>/override", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_override(unit_id):
    """Mark a student eligible regardless of attendance, or take the override away."""
    body = request.get_json(silent=True) or {}
    client_id, enabled = (body.get("client_id") or "").strip(), body.get("enabled")
    if not client_id or not isinstance(enabled, bool):
        return jsonify({"ok": False, "error": "client_id and enabled (true/false) required."}), 400
    email = (g.current_person or {}).get("email", "")
    try:
        changed = signup_service.apply_override(g.tenant, unit_id, client_id, enabled, email)
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.override", f"unit={unit_id} client={client_id} enabled={enabled}")
    return _ok(changed=changed)


# ── Student ──────────────────────────────────────────────────────────────────
@vessel_bp.route("/api/my/showcases", methods=["GET"])
@require_vessel_auth
@require_feature("showcases")
def api_my_showcases():
    """The signed-in student's showcase cards (empty when they have no client record)."""
    client_id = _my_client_id()
    empty = {"enabled": False, "cards": [], "summary": {"attended": 0, "signed_up": 0, "points": 0}, "past": []}
    return _ok(**(my_showcase_overview(g.tenant, client_id) if client_id else empty))


def _student_action(unit_id: str, action, audit_name: str):
    """Run a sign-up rule as the signed-in student; audit it; return the JSON response."""
    client_id = _my_client_id()
    if not client_id:
        return jsonify({"ok": False, "error": "No student record for this account."}), 403
    try:
        changed = action(g.tenant, unit_id, client_id)
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit(audit_name, f"unit={unit_id} client={client_id} changed={changed}")
    return _ok(changed=changed)


@vessel_bp.route("/api/showcase-units/<unit_id>/signup", methods=["POST"])
@require_vessel_auth
@require_feature("showcases")
def api_showcase_signup(unit_id):
    """Sign the signed-in student up (eligible only, while sign-ups are open)."""
    return _student_action(unit_id, signup_service.sign_up, "showcases.signup")


@vessel_bp.route("/api/showcase-units/<unit_id>/withdraw", methods=["POST"])
@require_vessel_auth
@require_feature("showcases")
def api_showcase_withdraw(unit_id):
    """Withdraw the signed-in student until sign-ups close."""
    return _student_action(unit_id, signup_service.withdraw, "showcases.withdraw")
