from functools import wraps
from flask import session, g, redirect, url_for, request, abort
from database import fetch_one
from shared_backend.auth.permissions import is_kamisama


def require_vessel_auth(f):
    """
    Gate vessel routes: verify vessel_person_id session belongs to an active
    identity in the current tenant. Blocks KamiSama from vessel-level access.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if not g.tenant:
            abort(404)

        person_id = session.get('vessel_person_id')
        vessel_slug = session.get('vessel_slug')

        if not person_id or vessel_slug != g.tenant['vessel_slug']:
            session.pop('vessel_person_id', None)
            session.pop('vessel_slug', None)
            # API endpoints must never return an HTML redirect — the fetch()
            # caller expects JSON and would choke on the login page HTML.
            if request.path.startswith('/api/'):
                from flask import jsonify
                return jsonify({"ok": False, "error": "Authentication required"}), 401
            return redirect(url_for('vessel.login', next=request.path))

        person = fetch_one(
            "SELECT * FROM persons WHERE id = ? AND is_active = 1",
            (person_id,)
        )
        if not person:
            session.pop('vessel_person_id', None)
            session.pop('vessel_slug', None)
            if request.path.startswith('/api/'):
                from flask import jsonify
                return jsonify({"ok": False, "error": "Authentication required"}), 401
            return redirect(url_for('vessel.login'))

        # KamiSama is completely invisible to vessel-level code
        if is_kamisama(person):
            abort(403)

        identity = fetch_one(
            "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?",
            (person_id, g.tenant['vessel_slug'])
        )
        if not identity:
            abort(403)

        identity = dict(identity)
        # Store original identity_type before any view-switch override so
        # renderer.py can still expose is_sm_user correctly while previewing.
        g.original_identity_type = identity.get('identity_type', '')
        active_role = session.get('vessel_active_role')
        # Apply session role override for owners AND stage managers (BigYes admins)
        if active_role and (identity.get('is_owner')
                            or identity.get('identity_type') == 'stage_manager'):
            identity['identity_type'] = active_role

        g.current_person = person
        g.current_identity = identity
        return f(*args, **kwargs)
    return decorated


def require_owner_access(f):
    """Additional gate for owner-only routes (finances, settings)."""
    @wraps(f)
    @require_vessel_auth
    def decorated(*args, **kwargs):
        if not g.current_identity.get('is_owner'):
            abort(403)
        return f(*args, **kwargs)
    return decorated


def require_finance_access(f):
    """Gate finance routes: owners pass unconditionally; non-owners need can_view_finances.

    An owner must never be locked out by their own identity row's can_view_finances
    flag — they are the ones who grant that flag to others.  Platform proxy callers
    (KamiSama) are blocked upstream by require_vessel_auth before reaching this gate.
    """
    @wraps(f)
    @require_vessel_auth
    def decorated(*args, **kwargs):
        identity = g.current_identity
        # Ownership alone is sufficient; can_view_finances is an additive grant
        # for non-owner staff, not a restriction on the owner themselves.
        if not (identity.get('is_owner') or identity.get('can_view_finances')):
            abort(403)
        return f(*args, **kwargs)
    return decorated
