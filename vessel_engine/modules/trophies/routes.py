"""Routes for Trophies feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('trophies') decorator.

Covers:
  - GET /api/trophies         — student's earned trophies (eager award eval)
  - GET /api/trophies/all     — all trophy definitions with earned-count stats
"""

from flask import g, jsonify
from vessel_engine.auth import require_vessel_auth
from vessel_engine.modules import require_feature
from vessel_engine.modules.trophies.db import (
    _check_and_award_trophies,
    get_student_trophies,
    get_all_trophies,
)
from vessel_engine.routes import vessel_bp


# ── Trophy API Endpoints ──────────────────────────────────────────────────────

@vessel_bp.route('/api/trophies', methods=['GET'])
@require_vessel_auth
@require_feature('trophies')
def api_trophies():
    """Return all trophies earned by the current student.

    Eagerly evaluates award criteria so any newly earned trophies appear
    immediately on page load.

    Returns:
        JSON {ok, trophies: [...]}.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "trophies": []})
    _check_and_award_trophies(g.tenant, person['email'])
    return jsonify({"ok": True, "trophies": get_student_trophies(g.tenant, person['email'])})


@vessel_bp.route('/api/trophies/all', methods=['GET'])
@require_vessel_auth
@require_feature('trophies')
def api_trophies_all():
    """Return all trophy definitions with earned-count statistics.

    Returns:
        JSON {ok, trophies: [...]}.
    """
    return jsonify({"ok": True, "trophies": get_all_trophies(g.tenant)})
