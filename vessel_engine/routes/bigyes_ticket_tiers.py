"""vessel_engine/routes/bigyes_ticket_tiers.py — BigYes show ticket-tier API.

Backs the ticket-tier list in admin.html's Show Costs & Fees drawer.
Split out of routes/bigyes.py in Phase 6.12b, when the four routes stopped
being stubs and started persisting to {prefix}_ticket_tiers.

  GET  /api/show/<show_id>/ticket-tiers        — list a show's tiers
  POST /api/show/<show_id>/ticket-tiers/add    — add a tier
  POST /api/show/ticket-tier/<tier_id>/update  — update a tier
  POST /api/show/ticket-tier/<tier_id>/delete  — delete a tier
"""

from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import (
    add_ticket_tier,
    delete_ticket_tier,
    get_show,
    get_ticket_tier,
    get_ticket_tiers,
    log_action,
    update_ticket_tier,
)
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

MIN_TIER_QUANTITY = 1
MIN_TIER_UNIT_PRICE = 0.0


# ── Payload validation ────────────────────────────────────────────────────────

def _parse_tier_fields(payload: dict, require_all: bool) -> tuple[dict, str | None]:
    """Validate a tier payload into typed fields.

    Args:
        payload:     Request JSON.
        require_all: True for add (label/quantity/unit_price required);
                     False for update (only supplied keys are checked).
    Returns:
        (fields, error) — error is a user-facing message, or None when valid.
    """
    fields = {}
    if 'label' in payload or require_all:
        label = (payload.get('label') or '').strip()
        if not label:
            return {}, 'Label is required.'
        fields['label'] = label
    if 'tier_type' in payload or require_all:
        fields['tier_type'] = payload.get('tier_type')
    if 'quantity' in payload or require_all:
        try:
            fields['quantity'] = int(payload.get('quantity'))
        except (TypeError, ValueError):
            return {}, 'Quantity must be a whole number.'
        if fields['quantity'] < MIN_TIER_QUANTITY:
            return {}, 'Quantity must be at least 1.'
    if 'unit_price' in payload or require_all:
        try:
            fields['unit_price'] = float(payload.get('unit_price'))
        except (TypeError, ValueError):
            return {}, 'Unit price must be a number.'
        if fields['unit_price'] < MIN_TIER_UNIT_PRICE:
            return {}, 'Unit price cannot be negative.'
    return fields, None


def _log_tier_action(action: str, detail: str) -> None:
    """Write a ticket-tier entry to the vessel audit log."""
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, action, detail, request.remote_addr)


# ── Routes ────────────────────────────────────────────────────────────────────

@vessel_bp.route('/api/show/<show_id>/ticket-tiers', methods=['GET'])
@require_vessel_auth
def api_show_ticket_tiers(show_id):
    """Return a show's persisted ticket tiers. 404 if the show doesn't exist.

    Returns:
        JSON {ok, tiers: [{id, show_id, label, tier_type, quantity, unit_price, created_at}]}.
    """
    if get_show(g.tenant, show_id) is None:
        return jsonify({"ok": False, "error": "Show not found."}), 404
    return jsonify({"ok": True, "tiers": get_ticket_tiers(g.tenant, show_id)})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers/add', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tiers_add(show_id):
    """Add a ticket tier to a show.

    Expects JSON: {label, tier_type, quantity, unit_price}. Unknown tier_type
    is stored as 'other'.

    Returns:
        JSON {ok, tier} (201); 400 on invalid input; 404 if the show doesn't exist.
    """
    if get_show(g.tenant, show_id) is None:
        return jsonify({"ok": False, "error": "Show not found."}), 404
    fields, error = _parse_tier_fields(request.get_json(silent=True) or {}, require_all=True)
    if error:
        return jsonify({"ok": False, "error": error}), 400
    tier = add_ticket_tier(g.tenant, show_id, **fields)
    _log_tier_action('ticket_tier_added', f'Ticket tier "{tier["label"]}" added to show {show_id}')
    return jsonify({"ok": True, "tier": tier}), 201


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/update', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_update(tier_id):
    """Update any subset of {label, tier_type, quantity, unit_price} on a tier.

    Returns:
        JSON {ok, tier}; 400 on invalid/empty input; 404 if the tier doesn't exist.
    """
    if get_ticket_tier(g.tenant, tier_id) is None:
        return jsonify({"ok": False, "error": "Ticket tier not found."}), 404
    fields, error = _parse_tier_fields(request.get_json(silent=True) or {}, require_all=False)
    if error or not fields:
        return jsonify({"ok": False, "error": error or "Nothing to update."}), 400
    update_ticket_tier(g.tenant, tier_id, **fields)
    _log_tier_action('ticket_tier_updated', f'Ticket tier {tier_id} updated')
    return jsonify({"ok": True, "tier": get_ticket_tier(g.tenant, tier_id)})


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/delete', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_delete(tier_id):
    """Delete a ticket tier.

    Returns:
        JSON {ok}; 404 if the tier doesn't exist.
    """
    if not delete_ticket_tier(g.tenant, tier_id):
        return jsonify({"ok": False, "error": "Ticket tier not found."}), 404
    _log_tier_action('ticket_tier_deleted', f'Ticket tier {tier_id} deleted')
    return jsonify({"ok": True})
