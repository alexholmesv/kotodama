"""Scene Library API. Staff add freely; teachers edit/delete only their own entries, stage managers and owners anything.

  GET  /api/scenes                    — all prompts (staff)
  POST /api/scenes/add                — {text, category}
  POST /api/scenes/<id>/update        — {text?, category?, is_active?}
  POST /api/scenes/<id>/delete
  POST /api/scenes/bulk-delete        — {ids: [...]}: delete many (each id must be changeable by the caller)
  POST /api/scenes/seed-starter       — stage managers/owners: add the vessel's shipped starter prompts (idempotent)
"""
import os

from flask import current_app, g, jsonify, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, log_action
from vessel_engine.db import scene_prompts as sp
from vessel_engine.modules.class_tracker.routes import _is_staff
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


def _deny_unless_allowed(prompt_id):
    """403 response unless the current identity may change this prompt (see sp.can_change)."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    exists, owner = sp.get_owner(_db(g.tenant), _p(g.tenant), prompt_id)
    if not exists:
        return jsonify({"ok": False, "error": "That prompt has left the building."}), 404
    if not sp.can_change(g.current_identity, (g.current_person or {}).get('id'), owner):
        return jsonify({"ok": False, "error": "You can only change prompts you added."}), 403
    return None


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
@require_vessel_auth
def api_scenes_update(prompt_id):
    denied = _deny_unless_allowed(prompt_id)
    if denied:
        return denied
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
@require_vessel_auth
def api_scenes_delete(prompt_id):
    denied = _deny_unless_allowed(prompt_id)
    if denied:
        return denied
    db, p = _db(g.tenant), _p(g.tenant)
    if not sp.delete_prompt(db, p, prompt_id):
        return jsonify({"ok": False, "error": "That prompt has left the building."}), 404
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'scene_prompt_deleted', 'Scene Library prompt deleted', request.remote_addr)
    return jsonify({"ok": True})


def vessel_seed_items() -> list[dict]:
    """The starter prompts the current vessel ships, or []."""
    slug = g.tenant.get('vessel_slug') or g.tenant['slug']
    root = os.path.join(current_app.root_path, current_app.config.get('INSTANCES_DIR', 'instances'), slug)
    return sp.load_seed_file(root)


@vessel_bp.route('/api/scenes/seed-starter', methods=['POST'])
@require_vessel_auth
def api_scenes_seed_starter():
    """Add the vessel's starter prompts once; existing prompts are never touched or duplicated."""
    if not sp.can_change(g.current_identity, None, None):
        return jsonify({"ok": False, "error": "Stage managers and owners only."}), 403
    items = vessel_seed_items()
    if not items:
        return jsonify({"ok": False, "error": "This vessel has no starter prompts."}), 404
    db, p = _db(g.tenant), _p(g.tenant)
    if sp.list_prompts(db, p):
        return jsonify({"ok": False, "error": "Starter prompts only load into an empty Scene Library."}), 409
    result = sp.seed_prompts(db, p, items)
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'scene_prompts_seeded', f"{result['added']} starter prompts added", request.remote_addr)
    return jsonify({"ok": True, **result})


@vessel_bp.route('/api/scenes/bulk-delete', methods=['POST'])
@require_vessel_auth
def api_scenes_bulk_delete():
    """Delete the selected prompts; refuses the whole batch if any of them is not the caller's to change."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    ids = (request.get_json(silent=True) or {}).get('ids')
    if not isinstance(ids, list) or not ids:
        return jsonify({"ok": False, "error": "Pick at least one prompt."}), 400
    db, p = _db(g.tenant), _p(g.tenant)
    pid = (g.current_person or {}).get('id')
    for prompt_id in ids:
        exists, owner = sp.get_owner(db, p, prompt_id)
        if exists and not sp.can_change(g.current_identity, pid, owner):
            return jsonify({"ok": False, "error": "You can only change prompts you added."}), 403
    deleted = sp.delete_prompts(db, p, ids)
    db.commit()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'scene_prompts_bulk_deleted', f'{deleted} Scene Library prompts deleted', request.remote_addr)
    return jsonify({"ok": True, "deleted": deleted})
