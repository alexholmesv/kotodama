"""vessel_engine/routes/accessibility.py — per-person accessibility settings (Phase 7).

  POST /api/me/accessibility-mode   {"mode": "nd" | "standard"}

Writes persons.accessibility_mode on the PLATFORM db, so the choice follows the
person into every vessel they belong to. No session write is needed: the renderer
reads the mode from g.current_person, which require_vessel_auth reloads from the
persons row on every request (see renderer.is_nd_mode).

Lives in its own module because routes/settings.py is already over Law 2's limit.
"""

from flask import g, jsonify, request

from database import execute
from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import log_action
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

# Must match the CHECK constraint on persons.accessibility_mode (db_init.py, Phase 7.1).
ACCESSIBILITY_MODES = frozenset({'standard', 'nd'})


@vessel_bp.route('/api/me/accessibility-mode', methods=['POST'])
@require_vessel_auth
def api_me_accessibility_mode():
    """Switch the signed-in person between standard and neurodivergent (ND) mode.

    Expects JSON: {"mode": "nd" | "standard"}.

    Returns:
        JSON {ok, mode}; 400 if mode is missing or not one of ACCESSIBILITY_MODES.
    """
    mode = (request.get_json(silent=True) or {}).get('mode')
    if mode not in ACCESSIBILITY_MODES:
        return jsonify({"ok": False, "error": "Mode must be 'nd' or 'standard'."}), 400
    execute(
        "UPDATE persons SET accessibility_mode = ? WHERE id = ?",
        (mode, g.current_person['id'])
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'accessibility_mode_changed',
               f'Accessibility mode set to {mode}', request.remote_addr)
    return jsonify({"ok": True, "mode": mode})
