"""vessel_engine/routes/dev_login.py — Local-only test login (QA).

Signs in a TAGGED test account (email starts with ``zz-qa-``) without a password so browser QA
can drive teacher / student screens. It answers 404 unless ALL of these hold:

  * env KOTODAMA_DEV_LOGIN == '1'  (never set in production)
  * the request host is ``localhost`` or ends with ``.localhost``
  * the client address is loopback
  * the account email starts with ``zz-qa-`` and has an identity on this vessel

Real accounts can never be signed in through this route.
"""

import os

from flask import abort, g, redirect, request, session, url_for

from database import fetch_one
from vessel_engine.routes import vessel_bp

TEST_PREFIX = 'zz-qa-'
_LOOPBACK = ('127.0.0.1', '::1')


def dev_login_allowed(host: str, remote_addr: str) -> bool:
    """True only for a flagged local dev server addressed via *.localhost from loopback."""
    if os.environ.get('KOTODAMA_DEV_LOGIN') != '1':
        return False
    name = (host or '').split(':')[0].lower()
    if name != 'localhost' and not name.endswith('.localhost'):
        return False
    return (remote_addr or '') in _LOOPBACK


@vessel_bp.route('/dev-login')
def dev_login():
    """GET /dev-login?email=zz-qa-...&next=/path — sign in a tagged test account."""
    if not dev_login_allowed(request.host, request.remote_addr):
        abort(404)
    email = (request.args.get('email') or '').strip().lower()
    if not email.startswith(TEST_PREFIX):
        abort(404)
    person = fetch_one("SELECT * FROM persons WHERE LOWER(email) = ? AND is_active = 1", (email,))
    if not person:
        abort(404)
    identity = fetch_one("SELECT id FROM identities WHERE person_id = ? AND tenant_slug = ?",
                         (person['id'], g.tenant['vessel_slug']))
    if not identity:
        abort(404)
    session.clear()
    session['vessel_person_id'] = person['id']
    session['vessel_slug'] = g.tenant['vessel_slug']
    nxt = request.args.get('next') or ''
    return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else url_for('vessel.dashboard'))
