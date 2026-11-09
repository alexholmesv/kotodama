"""Scene Library API (prompt pool for live challenges). Adding is open to staff; editing/deleting is admin-only.

  GET  /api/scenes                    — all prompts (staff)
  POST /api/scenes/add                — {text, category}
  POST /api/scenes/<id>/update        — {text?, category?, is_active?}
  POST /api/scenes/<id>/delete
"""
from flask import g, jsonify, request

from vessel_engine.auth import require_sm_access, require_vessel_auth
from vessel_engine.db import _db, _p, log_action
from vessel_engine.db import scene_prompts as sp
from vessel_engine.modules.class_tracker.routes import _is_staff
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


@vessel_bp.route('/api/scenes', methods=['GET'])
@require_vessel_auth
def api_scenes_list():
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    return jsonify({"ok": True, "prompts": sp.list_prompts(_db(g.tenant), _p(g.tenant)),
                    "categories": list(sp.CATEGORIES)})


@vessel_bp.route('/api/scenes/add', methods=['POST'])
@require_vessel_auth
def api_scenes_add():
    """Any staff member (teacher, stage manager, owner) may add a prompt; edit/delete stay admin-only."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    data = request.get_json(silent=True) or {}
    db, p = _db(g.tenant), _p(g.tenant)
    try:
        pid = sp.add_prompt(db, p, data.get('text'), data.get('category'),
                            (g.current_person or {}).get('id'))
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'scene_prompt_added', 'Scene Library prompt added', request.remote_addr)
    return jsonify({"ok": True, "id": pid})


@vessel_bp.route('/api/scenes/<prompt_id>/update', methods=['POST'])
@require_sm_access
def api_scenes_update(prompt_id):
    data = request.get_json(silent=True) or {}
    db, p = _db(g.tenant), _p(g.tenant)
    try:
        found = sp.update_prompt(db, p, prompt_id, data.get('text'), data.get('category'),
                                 data.get('is_active') if 'is_active' in data else None)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    if not found:
        return jsonify({"ok": False, "error": "That prompt has left the building."}), 404
    db.commit()
    return jsonify({"ok": True})


@vessel_bp.route('/api/scenes/<prompt_id>/delete', methods=['POST'])
@require_sm_access
def api_scenes_delete(prompt_id):
    db, p = _db(g.tenant), _p(g.tenant)
    if not sp.delete_prompt(db, p, prompt_id):
        return jsonify({"ok": False, "error": "That prompt has left the building."}), 404
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'scene_prompt_deleted', 'Scene Library prompt deleted', request.remote_addr)
    return jsonify({"ok": True})
