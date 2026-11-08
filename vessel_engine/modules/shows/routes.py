"""Routes for the Shows feature.

Migrated from vessel_engine/routes/bigyes.py (show CRUD + the 9 show/finance
routes), vessel_engine/routes/bigyes_ticket_tiers.py (4 ticket-tier routes),
and vessel_engine/routes/roster.py (/api/show-types, which had been left
behind in the original Phase 2 route split despite being 100% shows data).
All routes gated with @require_feature('shows') — Phase 14.2.

  GET  /backstage/shows                        — show management page
  GET  /api/backstage/shows                     — shows listing JSON
  GET  /api/show-types                          — show types listing JSON
  POST /api/show/create                         — create a show
  POST /api/show/update/<show_id>               — update a show
  POST /api/show/delete/<show_id>                — delete a show
  POST /api/shows/delete-all                     — delete every show
  GET  /api/show/<show_id>/finances              — fee ledger (stub)
  POST /api/show/<show_id>/finances/fee          — add fee line (stub)
  POST /api/finances/fee/delete/<fee_id>         — delete fee line (stub)
  GET  /api/show/<show_id>/ticket-tiers          — list a show's tiers
  POST /api/show/<show_id>/ticket-tiers/add      — add a tier
  POST /api/show/ticket-tier/<tier_id>/update    — update a tier
  POST /api/show/ticket-tier/<tier_id>/delete    — delete a tier
"""
import json
import uuid as _uuid_mod

from flask import g, jsonify, request

from vessel_engine.auth import require_vessel_auth, require_sm_access, require_finance_access
from vessel_engine.db import log_action
from vessel_engine.modules import require_feature
from vessel_engine.modules.shows.db import (
    add_ticket_tier,
    create_show,
    delete_all_shows,
    delete_show,
    delete_ticket_tier,
    get_show,
    get_show_types,
    get_shows,
    get_ticket_tier,
    get_ticket_tiers,
    update_show,
    update_ticket_tier,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

MIN_TIER_QUANTITY = 1
MIN_TIER_UNIT_PRICE = 0.0


# ---------------------------------------------------------------------------
# Page route — Backstage shows
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/shows')
@require_vessel_auth
@require_feature('shows')
def backstage_shows():
    """Render the BigYes show management page.

    Builds a shows-with-cast JSON blob for the bookings panel.  Falls back
    gracefully when the ``<p>_show_cast`` table does not yet exist.
    """
    from database import fetch_all as _fetch_all
    from vessel_engine.db import _db, _p, _table_exists
    # Local import: vessel_engine.context imports vessel_engine.modules.shows.db
    # at module level, so importing _build_bigyes_context at the top of this
    # file (which the shows package's __init__ imports eagerly) creates a
    # circular import — context.py is still mid-initialization when this
    # module's own import runs. Deferring to call time breaks the cycle,
    # same convention this function already uses for the other two imports
    # above it.
    from vessel_engine.context import _build_bigyes_context

    ctx = _build_bigyes_context(
        g.tenant,
        show_roster=False,
        show_section='shows_bookings',
        active_page='shows',
    )
    p, db = _p(g.tenant), _db(g.tenant)

    shows_with_cast = []
    for show in ctx.get('shows', []):
        cast = []
        if _table_exists(db, f'{p}_show_cast'):
            rows = _fetch_all(
                f"SELECT sc.performer_id, c.full_name "
                f"FROM {p}_show_cast sc LEFT JOIN {p}_clients c ON c.id = sc.performer_id "
                f"WHERE sc.show_id = ?",
                (show['id'],), db=db,
            )
            cast = [{'id': r['performer_id'], 'name': r['full_name'] or ''} for r in rows]
        shows_with_cast.append({**dict(show), 'cast': cast})

    ctx['shows_with_cast_json'] = json.dumps(shows_with_cast)
    return render_vessel_template('admin.html', **ctx)


# ---------------------------------------------------------------------------
# API — Shows / show types listing
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/backstage/shows')
@require_vessel_auth
@require_feature('shows')
def api_shows_list():
    """Return all shows for the current tenant as a JSON array."""
    shows = get_shows(g.tenant)
    return jsonify({"ok": True, "shows": [dict(s) for s in shows]})


@vessel_bp.route('/api/show-types', methods=['GET'])
@require_vessel_auth
@require_feature('shows')
def api_show_types():
    """Return all show types for the current vessel."""
    return jsonify(get_show_types(g.tenant))


# ---------------------------------------------------------------------------
# API — Show CRUD
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/create', methods=['POST'])
@require_sm_access
@require_feature('shows')
def api_show_create():
    """Create a new show.

    Expects JSON: {title, day (opt), time (opt), show_type_id (opt),
                   date (opt), cost (opt), capacity (opt), cast_ids (opt)}.

    Returns:
        JSON {ok, show_id}.
    """
    data  = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({"ok": False, "error": "Title is required."}), 400

    show_id = create_show(
        g.tenant,
        title=title,
        day=data.get('day') or None,
        time=data.get('time') or None,
        show_type_id=data.get('show_type_id') or None,
        date=data.get('date') or None,
        cost=data.get('cost') or None,
        capacity=int(data['capacity']) if data.get('capacity') else 0,
        cast_ids=data.get('cast_ids') or [],
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'show_created', f'Show "{title}" created', request.remote_addr)
    return jsonify({"ok": True, "show_id": show_id})


@vessel_bp.route('/api/show/update/<show_id>', methods=['POST'])
@require_sm_access
@require_feature('shows')
def api_show_update(show_id):
    """Update mutable fields on a show.

    Expects JSON with any subset of: {title, day, time, show_type_id, date,
    cost, capacity, tickets_sold, revenue_override}.

    Returns:
        JSON {ok}.
    """
    data   = request.get_json(silent=True) or {}
    fields = {k: v for k, v in data.items()
              if k in {'title', 'day', 'time', 'show_type_id', 'date', 'cost',
                       'capacity', 'tickets_sold', 'revenue_override'}}
    if 'capacity' in fields and fields['capacity'] is not None:
        fields['capacity'] = int(fields['capacity'])
    if 'tickets_sold' in fields and fields['tickets_sold'] is not None:
        fields['tickets_sold'] = int(fields['tickets_sold'])
    update_show(g.tenant, show_id, **fields)
    return jsonify({"ok": True})


@vessel_bp.route('/api/show/delete/<show_id>', methods=['POST'])
@require_sm_access
@require_feature('shows')
def api_show_delete(show_id):
    """Delete a single show and log the action.

    Returns:
        JSON {ok}.
    """
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'show_deleted', f'Show {show_id} deleted', request.remote_addr)
    delete_show(g.tenant, show_id)
    return jsonify({"ok": True})


@vessel_bp.route('/api/shows/delete-all', methods=['POST'])
@require_sm_access
@require_feature('shows')
def api_shows_delete_all():
    """Delete every show for the current tenant.

    Returns:
        JSON {ok, deleted: int}.
    """
    count = delete_all_shows(g.tenant)
    return jsonify({"ok": True, "deleted": count})


# ---------------------------------------------------------------------------
# API — Show finances (stubs)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/<show_id>/finances', methods=['GET'])
@require_vessel_auth
@require_feature('shows')
def api_show_finances(show_id):
    """Return fee ledger entries for a show (stub)."""
    return jsonify({"ok": True, "entries": [], "total": 0})


@vessel_bp.route('/api/show/<show_id>/finances/fee', methods=['POST'])
@require_finance_access
@require_feature('shows')
def api_show_finances_fee(show_id):
    """Add an ad-hoc fee line to a show (stub — returns synthesised object).

    Expects JSON: {title, fee_amount}.

    Returns:
        JSON {ok, fee}.
    """
    data = request.get_json(silent=True) or {}
    fee  = {
        "id":         str(_uuid_mod.uuid4()),
        "title":      (data.get('title') or '').strip(),
        "fee_amount": float(data.get('fee_amount') or 0),
    }
    return jsonify({"ok": True, "fee": fee})


@vessel_bp.route('/api/finances/fee/delete/<fee_id>', methods=['POST'])
@require_finance_access
@require_feature('shows')
def api_finances_fee_delete(fee_id):
    """Delete a finances fee entry (stub)."""
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Ticket-tier payload validation
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# API — Ticket tiers
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/<show_id>/ticket-tiers', methods=['GET'])
@require_vessel_auth
@require_feature('shows')
def api_show_ticket_tiers(show_id):
    """Return a show's persisted ticket tiers. 404 if the show doesn't exist.

    Returns:
        JSON {ok, tiers: [{id, show_id, label, tier_type, quantity, unit_price, created_at}]}.
    """
    if get_show(g.tenant, show_id) is None:
        return jsonify({"ok": False, "error": "Show not found."}), 404
    return jsonify({"ok": True, "tiers": get_ticket_tiers(g.tenant, show_id)})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers/add', methods=['POST'])
@require_sm_access
@require_feature('shows')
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
@require_sm_access
@require_feature('shows')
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
@require_sm_access
@require_feature('shows')
def api_show_ticket_tier_delete(tier_id):
    """Delete a ticket tier.

    Returns:
        JSON {ok}; 404 if the tier doesn't exist.
    """
    if not delete_ticket_tier(g.tenant, tier_id):
        return jsonify({"ok": False, "error": "Ticket tier not found."}), 404
    _log_tier_action('ticket_tier_deleted', f'Ticket tier {tier_id} deleted')
    return jsonify({"ok": True})
