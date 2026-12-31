"""App-wide CSRF protection (MASTER_PLAN 13.1), rolled out vessel by vessel.

Flask-WTF generates and verifies the tokens. Instead of editing ~150 templates, this module:
  * injects <meta name="csrf-token"> and static/kotodama-csrf.js into every HTML page of a
    protected scope; the script adds the token header to same-origin fetch/XHR and a hidden
    field to POST forms (static/kotodama-csrf.js);
  * rejects state-changing requests in that scope that carry no valid token.

Protected scope = the Scrying Pool (admin prefix) + every vessel slug listed in the
CSRF_ENFORCED_VESSELS env var (comma separated, default DEFAULT_ENFORCED_VESSELS).
Adding a vessel to that list is the only step needed to protect it.
"""
import os

from flask import Flask, g, jsonify, request
from flask_wtf.csrf import CSRFError, CSRFProtect, generate_csrf

DEFAULT_ENFORCED_VESSELS = 'improvazilla,dojodesk,kinkfession'  # dojodesk added 2026-12-16 (Phase 22)
ENFORCED_VESSELS_ENV = 'CSRF_ENFORCED_VESSELS'
SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS', 'TRACE'})
SCRIPT_URL = '/static/kotodama-csrf.js'
INJECTION_MARKER = 'name="csrf-token"'
HEAD_CLOSE = '</head>'

csrf = CSRFProtect()


def enforced_vessel_slugs() -> frozenset[str]:
    raw = os.environ.get(ENFORCED_VESSELS_ENV, DEFAULT_ENFORCED_VESSELS)
    return frozenset(s.strip() for s in raw.split(',') if s.strip())


def csrf_enforced_here(app: Flask) -> bool:
    """True when this request belongs to a protected scope and CSRF is switched on."""
    if not app.config.get('WTF_CSRF_ENABLED', True):
        return False
    if request.path.startswith('/' + app.config['ADMIN_SECRET_PATH']):
        return True
    tenant = g.get('tenant')
    return bool(tenant) and tenant.get('vessel_slug') in enforced_vessel_slugs()


def _wants_json() -> bool:
    return request.path.startswith('/api/') or request.is_json or request.accept_mimetypes.best == 'application/json'


def _inject_into_html(response, token: str):
    """Insert the token meta tag + client script before </head>; no-op for other bodies."""
    if response.direct_passthrough or response.mimetype != 'text/html':
        return response
    html = response.get_data(as_text=True)
    if HEAD_CLOSE not in html or INJECTION_MARKER in html:
        return response
    tags = f'<meta name="csrf-token" content="{token}"><script src="{SCRIPT_URL}"></script>'
    response.set_data(html.replace(HEAD_CLOSE, tags + HEAD_CLOSE, 1))
    return response


def init_csrf(app: Flask) -> None:
    """Wire CSRF into the app. Call AFTER resolve_tenant is registered (needs g.tenant)."""
    app.config['WTF_CSRF_CHECK_DEFAULT'] = False  # we decide per request below
    app.config.setdefault('WTF_CSRF_TIME_LIMIT', None)  # token lives as long as the session
    csrf.init_app(app)

    @app.before_request
    def _verify_csrf_token():
        if request.method in SAFE_METHODS or not csrf_enforced_here(app):
            return None
        csrf.protect()  # raises CSRFError on a missing/invalid token
        return None

    @app.after_request
    def _inject_csrf_client(response):
        if csrf_enforced_here(app) and response.status_code < 400:
            return _inject_into_html(response, generate_csrf())
        return response

    @app.errorhandler(CSRFError)
    def _csrf_rejected(error: CSRFError):
        app.logger.warning('CSRF rejected %s %s: %s', request.method, request.path, error.description)
        message = 'Your session expired or the request was not trusted. Reload the page and try again.'
        if _wants_json():
            return jsonify({'ok': False, 'error': message, 'csrf': True}), 400
        return message, 400
