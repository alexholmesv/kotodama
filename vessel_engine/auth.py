"""Authorization decorators for vessel-level routes.

Enforces active identity validation, vessel ownership checks, and finance access.
"""
import logging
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
            # Previewing a non-admin role: money (and other admin-only data) must be hidden
            # exactly as for a real teacher/student, even though the real account is the owner.
            if active_role in ('teacher', 'student'):
                identity['previewing'] = active_role

        g.current_person = person
        g.current_identity = identity
        _list_owner_once(person, identity)
        return f(*args, **kwargs)
    return decorated


def _list_owner_once(person, identity) -> None:
    """On the first request of a session, make sure every owner of this vessel has a roster row.

    Any signed-in member triggers it (not just the owner), so an owner who has not visited yet still
    appears in Performers as soon as a stage manager opens the app. No more ghost owners.
    The demo owner's own first request also enrols them in every active class.
    """
    flag = f"{g.tenant['vessel_slug']}:{person['id']}"
    if session.get('vessel_owners_listed') == flag:
        return
    from vessel_engine.db.owner_clients import ensure_demo_member, ensure_vessel_owners_listed
    from vessel_engine.test_accounts import is_demo_owner
    try:
        ensure_vessel_owners_listed(g.tenant)
        if is_demo_owner(person, identity):
            ensure_demo_member(g.tenant, person)
    except Exception:
        logging.getLogger(__name__).exception("Could not list owners of %s", g.tenant.get('vessel_slug'))
        return
    session['vessel_owners_listed'] = flag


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


def has_finance_access(identity) -> bool:
    """Owner or can_view_finances, but never while previewing a teacher/student view."""
    identity = identity or {}
    if identity.get('previewing'):
        return False
    return bool(identity.get('is_owner') or identity.get('can_view_finances'))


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
        if not has_finance_access(identity):
            abort(403)
        return f(*args, **kwargs)
    return decorated


def require_sm_access(f):
    """Restrict route access to vessel owners and stage managers.

    Stacks on require_vessel_auth. Added 2026-11-08 after a role-access audit
    found several mutating CRUD endpoints (/api/person/create, /api/class/create,
    /api/class/<id>/update, /api/show/create) gated only by require_vessel_auth —
    meaning any logged-in identity, including a student, could call them directly
    (curl/devtools) even though the matching UI buttons are hidden from non-SM
    roles in the templates. UI visibility was never a security boundary; this is.

    Teachers are deliberately NOT included here: per the Design Standards doc's
    role model, roster/show/class management is a Stage Manager (+ owner)
    responsibility, not a Teacher one.

    Returns:
        Decorated function. Returns 403 if person is neither an owner nor a
        stage manager (checked against original_identity_type so a SM
        previewing the student/teacher view via /switch-view doesn't lock
        themselves out of the very endpoints the preview is meant to test).
    """
    @wraps(f)
    @require_vessel_auth
    def decorated(*args, **kwargs):
        identity = g.current_identity
        original_type = getattr(g, 'original_identity_type', identity.get('identity_type'))
        if not (identity.get('is_owner') or original_type == 'stage_manager'):
            abort(403)
        return f(*args, **kwargs)
    return decorated
