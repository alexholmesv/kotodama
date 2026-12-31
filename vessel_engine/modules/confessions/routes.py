"""Routes for the confessions module, gated by @require_feature('confessions').

  - GET  /confesar                          public page
  - POST /api/confessions                   public: {body, adult}
  - GET  /pantalla                          owner: projection
  - GET  /api/confessions/screen            owner: visible entries
  - GET  /moderar                           owner: hide / show
  - GET  /api/confessions                   owner: every entry
  - POST /api/confessions/<id>/visibility   owner: {hidden}
  - POST /api/confessions/delete-all        owner: {confirm}
"""
from flask import g, jsonify, request

from shared_backend.utils.anonymous_logging import ANONYMOUS_HEADER
from vessel_engine.auth import require_owner_access
from vessel_engine.modules import feature_enabled, require_feature
from vessel_engine.modules.confessions.db import (
    add_confession,
    delete_all,
    list_all,
    list_visible,
    set_hidden,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp

MAX_LENGTH = 280


@vessel_bp.after_app_request
def _mark_anonymous(response):
    """Keep every request to a confessions vessel out of the access log."""
    tenant = g.get('tenant')
    if tenant and feature_enabled(tenant, 'confessions'):
        response.headers[ANONYMOUS_HEADER] = '1'
    return response


def _bad_request(reason: str):
    return jsonify({"ok": False, "error": reason}), 400


@vessel_bp.route('/confesar')
@require_feature('confessions')
def confession_form():
    return render_vessel_template('confesar.html', max_length=MAX_LENGTH)


@vessel_bp.route('/api/confessions', methods=['POST'])
@require_feature('confessions')
def confession_submit():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload.get('adult') is not True:
        return _bad_request('adult')
    body = payload.get('body')
    body = body.strip() if isinstance(body, str) else ''
    if not body or len(body) > MAX_LENGTH:
        return _bad_request('length')
    add_confession(g.tenant, body)
    return jsonify({"ok": True})


@vessel_bp.route('/pantalla')
@require_feature('confessions')
@require_owner_access
def confession_screen():
    return render_vessel_template('pantalla.html')


@vessel_bp.route('/api/confessions/screen')
@require_feature('confessions')
@require_owner_access
def confession_screen_feed():
    return jsonify({"ok": True, "items": list_visible(g.tenant)})


@vessel_bp.route('/moderar')
@require_feature('confessions')
@require_owner_access
def confession_moderation():
    return render_vessel_template('moderar.html')


@vessel_bp.route('/api/confessions')
@require_feature('confessions')
@require_owner_access
def confession_list():
    return jsonify({"ok": True, "items": list_all(g.tenant)})


@vessel_bp.route('/api/confessions/<int:confession_id>/visibility', methods=['POST'])
@require_feature('confessions')
@require_owner_access
def confession_visibility(confession_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get('hidden'), bool):
        return _bad_request('hidden')
    set_hidden(g.tenant, confession_id, payload['hidden'])
    return jsonify({"ok": True})


@vessel_bp.route('/api/confessions/delete-all', methods=['POST'])
@require_feature('confessions')
@require_owner_access
def confession_delete_all():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload.get('confirm') is not True:
        return _bad_request('confirm')
    delete_all(g.tenant)
    return jsonify({"ok": True})
