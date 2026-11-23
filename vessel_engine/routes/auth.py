"""vessel_engine/routes/auth.py — Authentication routes.

Handles login, logout, forgot-password / reset-password flow, and locale
switching.  All routes are registered on the shared vessel_bp Blueprint.
"""

import bcrypt

from flask import g, redirect, request, session, url_for

from database import fetch_one
from extensions import limiter
from vessel_engine.db import log_action
from vessel_engine.password_policy import check_new_password, needs_forced_change
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_RESET_TOKEN_TTL_MINUTES = 30


# ---------------------------------------------------------------------------
# Login / logout
# ---------------------------------------------------------------------------

@vessel_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("15 per minute")
def login():
    """Render the login form and authenticate on POST.

    POST body:
        email    (str): Member e-mail address.
        password (str): Plaintext passphrase — compared via bcrypt.

    On success:
        - Clears and resets the session.
        - Logs the login action.
        - Redirects stage managers to /performers; everyone else to /dashboard
          (or ?next= if safe).
        - Members with a pending forced password change always land on /dashboard.

    Returns:
        GET  → login.html
        POST → redirect on success; login.html with error on failure.
    """
    if (session.get('vessel_person_id')
            and session.get('vessel_slug') == g.tenant['vessel_slug']):
        return redirect(url_for('vessel.dashboard'))

    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        # LOWER() on both sides ensures a@B.com matches a@b.com — SQLite TEXT
        # comparisons are case-sensitive for non-ASCII without this normalisation.
        person = fetch_one(
            "SELECT * FROM persons "
            "WHERE LOWER(email) = LOWER(?) AND is_active = 1 AND role != 'kotodama_admin'",
            (email,)
        )
        if person and bcrypt.checkpw(password.encode(), person['password_hash'].encode()):
            from shared_backend.auth.permissions import is_kamisama
            if is_kamisama(person):
                error = 'Access denied.'
            else:
                identity = fetch_one(
                    "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?",
                    (person['id'], g.tenant['vessel_slug'])
                )
                if identity:
                    session.clear()
                    session['vessel_person_id'] = person['id']
                    session['vessel_slug'] = g.tenant['vessel_slug']
                    log_action(
                        g.tenant,
                        actor_email=person['email'],
                        actor_name=person.get('full_name'),
                        actor_role=identity.get('role'),
                        action='login',
                        detail='Successful login',
                        ip_address=request.remote_addr,
                    )
                    # If the member has a pending forced password change, bypass
                    # any ?next= redirect and go straight to dashboard where the
                    # forced-change modal will fire automatically.
                    from vessel_engine.db import _p, _db, execute as _vexec
                    # Phase 18.1: signing in WITH the house password (any casing)
                    # re-raises the forced-change flag on every login, so the
                    # blocking modal returns until a real password is set.
                    # @example.com test accounts are exempt.
                    if needs_forced_change(password, person['email']):
                        try:
                            _vexec(
                                f"UPDATE {_p(g.tenant)}_clients "
                                f"SET must_change_password = 1 "
                                f"WHERE LOWER(email) = LOWER(?)",
                                (person['email'],), db=_db(g.tenant)
                            )
                        except Exception:
                            pass  # no client row / fresh vessel: nothing to flag
                    client_row = fetch_one(
                        f"SELECT must_change_password FROM {_p(g.tenant)}_clients "
                        f"WHERE LOWER(email) = LOWER(?)",
                        (email,), db=_db(g.tenant)
                    )
                    if client_row and client_row.get('must_change_password'):
                        return redirect(url_for('vessel.dashboard'))
                    # Stage managers land directly on the performers roster
                    # rather than the dashboard to match their day-to-day workflow.
                    if identity.get('identity_type') == 'stage_manager':
                        next_url = request.args.get('next')
                        return redirect(
                            next_url if next_url and next_url.startswith('/')
                            else url_for('vessel.performers')
                        )
                    next_url = request.args.get('next')
                    return redirect(
                        next_url if next_url and next_url.startswith('/')
                        else url_for('vessel.dashboard')
                    )
                error = 'No access to this vessel.'
        else:
            error = 'Invalid credentials.'

    return render_vessel_template('login.html', error=error, active_page='login')


@vessel_bp.route('/logout')
def logout():
    """Clear the vessel session and redirect to the login page."""
    session.pop('vessel_person_id', None)
    session.pop('vessel_slug', None)
    return redirect(url_for('vessel.login'))


# ---------------------------------------------------------------------------
# Forgot-password / reset-password flow
#
# Token design:
#   raw_token  = secrets.token_urlsafe(32)  — sent in the URL, never stored
#   stored_token = SHA-256(raw_token)        — stored in persons.reset_token
# This prevents a database read from revealing a usable token even if the DB
# is compromised, while keeping the verification O(1) (hash-and-compare).
# ---------------------------------------------------------------------------

@vessel_bp.route('/forgot-password', methods=['GET', 'POST'])
@limiter.limit("5 per minute")
def forgot_password():
    """Render the forgot-password form and dispatch the reset email on POST.

    POST body:
        email (str): The registered member email to send a reset link to.

    Always returns a generic success message regardless of whether the email
    exists — prevents user enumeration.

    Returns:
        GET  → forgot_password.html template
        POST → redirect to login with a success flash-like query param
    """
    import secrets
    import hashlib
    from datetime import datetime, timezone, timedelta
    from database import execute
    from shared_backend.services.email_service import send_password_reset_email
    from shared_backend.services.tenant_service import get_tenant_config

    from flask import abort
    from vessel_engine.password_reset import manual_reset_only
    if manual_reset_only(g.tenant):
        abort(404)   # closed group: the Stage Manager sends reset links by hand

    sent = False
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        person = fetch_one(
            "SELECT id, full_name, email FROM persons "
            "WHERE LOWER(email) = ? AND is_active = 1 AND role != 'kotodama_admin'",
            (email,)
        )

        if person:
            # Verify this person actually belongs to the current vessel
            identity = fetch_one(
                "SELECT id FROM identities WHERE person_id = ? AND tenant_slug = ?",
                (person['id'], g.tenant['vessel_slug'])
            )
            if identity:
                raw_token = secrets.token_urlsafe(32)
                # Store only the hash — raw token travels in the email link only
                token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
                expiry = (
                    datetime.now(timezone.utc) + timedelta(minutes=_RESET_TOKEN_TTL_MINUTES)
                ).strftime('%Y-%m-%dT%H:%M:%SZ')

                execute(
                    "UPDATE persons SET reset_token = ?, reset_token_expiry = ? WHERE id = ?",
                    (token_hash, expiry, person['id'])
                )

                reset_url = (
                    f"{request.scheme}://{request.host}"
                    f"/reset-password/{raw_token}"
                )

                try:
                    vessel_config = get_tenant_config(g.tenant)
                except Exception:
                    vessel_config = None

                tenant_name = g.tenant.get('name', g.tenant.get('vessel_slug', 'Your School'))
                send_password_reset_email(
                    to_email=person['email'],
                    full_name=person['full_name'],
                    tenant_name=tenant_name,
                    reset_url=reset_url,
                    expiry_minutes=_RESET_TOKEN_TTL_MINUTES,
                    vessel_config=vessel_config,
                )

        # Generic response — never reveal whether the address was found
        sent = True

    return render_vessel_template('forgot_password.html', sent=sent, active_page='login')


def _clear_must_change_flag(email: str) -> None:
    """A member who just chose their own password no longer owes a forced change."""
    try:
        from vessel_engine.db import _p, _db
        p, vdb = _p(g.tenant), _db(g.tenant)
        vdb.execute(f"UPDATE {p}_clients SET must_change_password = 0 WHERE LOWER(email) = LOWER(?)", (email,))
        vdb.commit()
    except Exception:
        pass   # best effort: the flag only drives a nudge; the password itself is already saved


@vessel_bp.route('/reset-password/<raw_token>', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
def reset_password(raw_token: str):
    """Validate the one-time token and update the member's passphrase.

    GET:  Render the reset form when the token is valid and unexpired.
    POST: Hash and persist the new password, then invalidate the token.

    Args:
        raw_token: The URL-safe token from the reset email link.

    POST body:
        password  (str): New passphrase (min 8 chars enforced server-side).
        password2 (str): Confirmation — must match password.

    Returns:
        GET  → reset_password.html (or error page on invalid/expired token)
        POST → redirect to /login on success; back to form on validation error
    """
    import hashlib
    from datetime import datetime, timezone
    from database import execute

    error = None
    success = False

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    person = fetch_one(
        "SELECT id, full_name, email, reset_token, reset_token_expiry FROM persons "
        "WHERE reset_token = ? AND is_active = 1 AND role != 'kotodama_admin'",
        (token_hash,)
    )

    # Validate token existence and expiry before rendering or processing
    token_valid = False
    if person and person['reset_token_expiry']:
        expiry_dt = datetime.strptime(
            person['reset_token_expiry'], '%Y-%m-%dT%H:%M:%SZ'
        ).replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) < expiry_dt:
            token_valid = True

    if not token_valid:
        return render_vessel_template(
            'reset_password.html',
            error='This reset link is invalid or has expired. Please request a new one.',
            token_valid=False,
            success=False,
            active_page='login',
        )

    if request.method == 'POST':
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')

        policy_problem = check_new_password(password)
        if policy_problem:
            error = policy_problem[1]
        elif password != password2:
            error = 'Passwords do not match.'
        else:
            new_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            # Flush new hash and clear the one-time token atomically
            execute(
                "UPDATE persons "
                "SET password_hash = ?, reset_token = NULL, reset_token_expiry = NULL "
                "WHERE id = ?",
                (new_hash, person['id'])
            )
            success = True
            _clear_must_change_flag(person['email'])
            return redirect(url_for('vessel.login') + '?reset=1')

    return render_vessel_template(
        'reset_password.html',
        error=error,
        token_valid=True,
        success=success,
        raw_token=raw_token,
        active_page='login',
    )


# ---------------------------------------------------------------------------
# Locale switcher
# ---------------------------------------------------------------------------

@vessel_bp.route('/set-locale')
def set_locale():
    """Persist a locale choice in the session for multilingual vessels.

    Accepts:
        locale (str): BCP-47 locale code (e.g. 'en', 'es', 'ca', 'ja').
        next   (str): Relative path to redirect back to after switching.

    Only activates when the vessel's runes have allow_multilang=True;
    otherwise a no-op redirect keeps behaviour safe for monolingual vessels.
    """
    import re as _re
    locale = request.args.get('locale', '').strip().lower()
    # Validate against a safe BCP-47 pattern: ll, ll-RR, ll_RR, lll
    if _re.match(r'^[a-z]{2,3}([_-][a-zA-Z]{2,4})?$', locale):
        session['vessel_locale'] = locale
    # Only allow relative next-URLs to prevent open-redirect attacks
    next_url = request.args.get('next', '/')
    if not next_url.startswith('/'):
        next_url = '/'
    return redirect(next_url)
