"""Routes for the showcases module: showcase units of a class.

Gated by @require_feature('showcases'). Staff (teacher, stage manager, owner) may read a
class's units; only stage managers and owners change them. Updates and deletes are POST,
like the rest of the class API.

Covers:
  - GET  /api/class/<class_id>/showcases          — switch state + units with their live numbers
  - POST /api/class/<class_id>/showcases/switch   — {enabled: bool}
  - POST /api/class/<class_id>/showcase-units     — create a unit
  - POST /api/showcase-units/<unit_id>/update     — change any unit field
  - POST /api/showcase-units/<unit_id>/delete     — remove a unit (attendance is untouched)
"""
from flask import g, jsonify, request

from vessel_engine.auth import require_sm_access, require_vessel_auth
from vessel_engine.db import log_action
from vessel_engine.modules import require_feature
from vessel_engine.modules.showcases.db import (
    EDITABLE_FIELDS,
    create_unit,
    delete_unit,
    get_has_showcases,
    list_units,
    set_has_showcases,
    update_unit,
)
from vessel_engine.modules.showcases.progress import describe_unit
from vessel_engine.modules.showcases.validation import ShowcaseNotFoundError, ShowcaseUnitError
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor
from vessel_engine.staff_roles import ADMIN_TYPES

STAFF_IDENTITIES = frozenset({"teacher"}) | ADMIN_TYPES


# ── Helpers ──────────────────────────────────────────────────────────────────
def _is_staff() -> bool:
    """True for a teacher, stage manager or owner."""
    identity = g.current_identity or {}
    return bool(identity.get("is_owner")) or \
        (identity.get("identity_type") or "").strip().lower() in STAFF_IDENTITIES


def _unit_payload(unit: dict) -> dict:
    """A unit row plus what its requirement means right now."""
    return {**unit, **describe_unit(g.tenant, unit)}


def _failure(error: ShowcaseUnitError):
    """JSON error response: 404 for something missing, 400 for invalid input."""
    status = 404 if isinstance(error, ShowcaseNotFoundError) else 400
    return jsonify({"ok": False, "error": str(error)}), status


def _audit(action: str, detail: str) -> None:
    email, name, role = _actor()
    log_action(g.tenant, email, name, role, action, detail)


# ── Reading ──────────────────────────────────────────────────────────────────
@vessel_bp.route("/api/class/<class_id>/showcases", methods=["GET"])
@require_vessel_auth
@require_feature("showcases")
def api_showcases_get(class_id):
    """The class's showcase switch and its units, earliest first. Staff only."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    try:
        enabled = get_has_showcases(g.tenant, class_id)
    except ShowcaseUnitError as error:
        return _failure(error)
    units = [_unit_payload(unit) for unit in list_units(g.tenant, class_id)]
    return jsonify({"ok": True, "has_showcases": enabled, "units": units})


# ── Changing ─────────────────────────────────────────────────────────────────
@vessel_bp.route("/api/class/<class_id>/showcases/switch", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcases_switch(class_id):
    """Turn showcases on or off for a class. Turning off keeps the units."""
    enabled = (request.get_json(silent=True) or {}).get("enabled")
    if not isinstance(enabled, bool):
        return jsonify({"ok": False, "error": "'enabled' must be true or false."}), 400
    try:
        set_has_showcases(g.tenant, class_id, enabled)
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.switch", f"class={class_id} enabled={enabled}")
    return jsonify({"ok": True, "has_showcases": enabled})


@vessel_bp.route("/api/class/<class_id>/showcase-units", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_unit_create(class_id):
    """Add a unit. Requirement defaults to 70 percent when not given."""
    body = request.get_json(silent=True) or {}
    fields = {key: body[key] for key in EDITABLE_FIELDS if key in body}
    try:
        unit = create_unit(g.tenant, class_id, **{"name": None, "start_date": None, "end_date": None, **fields})
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.unit_create", f"class={class_id} unit={unit['id']} name={unit['name']}")
    return jsonify({"ok": True, "unit": _unit_payload(unit)})


@vessel_bp.route("/api/showcase-units/<unit_id>/update", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_unit_update(unit_id):
    """Change any of name, start_date, end_date, threshold_type, threshold_value."""
    body = request.get_json(silent=True) or {}
    changes = {key: body[key] for key in EDITABLE_FIELDS if key in body}
    if not changes:
        return jsonify({"ok": False, "error": "No editable fields supplied."}), 400
    try:
        unit = update_unit(g.tenant, unit_id, **changes)
    except ShowcaseUnitError as error:
        return _failure(error)
    _audit("showcases.unit_update", f"unit={unit_id} fields={','.join(sorted(changes))}")
    return jsonify({"ok": True, "unit": _unit_payload(unit)})


@vessel_bp.route("/api/showcase-units/<unit_id>/delete", methods=["POST"])
@require_sm_access
@require_feature("showcases")
def api_showcase_unit_delete(unit_id):
    """Remove a unit. Roll call is never touched."""
    if not delete_unit(g.tenant, unit_id):
        return jsonify({"ok": False, "error": "Showcase unit not found."}), 404
    _audit("showcases.unit_delete", f"unit={unit_id}")
    return jsonify({"ok": True})
