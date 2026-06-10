"""Authorization decorators for vessel-level routes.

Enforces active identity validation, vessel ownership checks, and finance access.
"""
from functools import wraps
from flask import session, g, redirect, url_for, request, abort
from database import fetch_one
from shared_backend.auth.permissions import is_kamisama


# ── Vessel Access Gates ─────────────────────────────────────────────────────

def require_vessel_auth(f):
    """Verify session person_id belongs to an active identity in the current vessel.

    Gate function. Validates:
    - vessel_person_id exists and matches current tenant
    - Person row is is_active=1
    - Person has an identity record for this vessel
    - Person is not KamiSama (platform admins are blocked from vessel access)

    Side effects on decorated function:
    - Sets g.current_person (persons row)
    - Sets g.current_identity (identities row)
    - Sets g.original_identity_type (for renderer to detect role overrides)
    - Applies vessel_active_role override if owner or stage_manager

    Returns:
        Decorated function. Returns 401 JSON or login redirect if auth fails.
        Returns 403 if person found but is KamiSama or has no identity in vessel.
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
    """Restrict route access to vessel owners only.

    Stacks on require_vessel_auth. After identity validation, checks is_owner flag.

    Returns:
        Decorated function. Returns 403 if person is not a vessel owner.
    """
    @wraps(f)
    @require_vessel_auth
    def decorated(*args, **kwargs):
        if not g.current_identity.get('is_owner'):
            abort(403)
        return f(*args, **kwargs)
    return decorated


def require_finance_access(f):
    """Restrict route access to owners or persons with can_view_finances permission.

    Stacks on require_vessel_auth. Owners always pass (they grant permissions to others).
    Non-owners must have can_view_finances=1 in their identity row.

    Note: KamiSama (platform admins) are blocked by require_vessel_auth upstream and
    never reach this gate.

    Returns:
        Decorated function. Returns 403 if person lacks both owner status and finance permission.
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
