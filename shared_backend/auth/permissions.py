"""Platform and vessel-level permission checking and role validation.

Enforces KamiSama isolation (platform admin accounts are invisible to vessel code),
tenant identity validation, and permission gates (owner, finance access).
"""
from functools import wraps
from flask import session, abort, g

_KAMISAMA_ROLE = 'kotodama_admin'
_KAMISAMA_NAME = 'KamiSama'


# ── Role Detection ──────────────────────────────────────────────────────────

def is_kamisama(person: dict) -> bool:
    """Check if person is platform admin (KamiSama).

    Args:
        person: persons row dict

    Returns:
        True if role is 'kotodama_admin' and full_name is 'KamiSama'
    """
    return (
        person.get('role') == _KAMISAMA_ROLE
        and person.get('full_name') == _KAMISAMA_NAME
    )


# ── Platform-Level Gates ────────────────────────────────────────────────────

def require_kamisama(f):
    """Route decorator: gate access to KamiSama (platform admin) only.

    Validates person_id in session, checks person is active KamiSama, injects g.current_person.
    Redirects to admin login if not authenticated; returns 403 if not KamiSama.

    Returns:
        Decorated function that returns 403 if not KamiSama, or executes route if authorized
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        person_id = session.get('person_id')
        if not person_id:
            from flask import redirect, url_for, request
            return redirect(url_for('admin.login', next=request.path))

        from database import fetch_one
        person = fetch_one(
            "SELECT * FROM persons WHERE id = ? AND is_active = 1",
            (person_id,)
        )
        if not person or not is_kamisama(person):
            abort(403)

        g.current_person = person
        return f(*args, **kwargs)
    return decorated


# ── KamiSama Isolation ──────────────────────────────────────────────────────

def block_kamisama_mutation(target_person: dict):
    """Prevent vessel-level code from mutating KamiSama records.

    Called by any vessel user-management operation (edit, delete, permission grant)
    before executing writes. Ensures platform admin accounts cannot be modified
    from within vessel context.

    Args:
        target_person: persons row dict (user being modified)

    Raises:
        PermissionError: if target_person is KamiSama
    """
    if is_kamisama(target_person):
        raise PermissionError(
            "KamiSama accounts are immutable. Vessel-level operations cannot modify platform authority."
        )


def get_audit_actor(person: dict) -> str:
    """Get masked identity for audit log writes (shadow isolation for KamiSama).

    Args:
        person: persons row dict

    Returns:
        'Kotodama Admin' if person is KamiSama, otherwise person's email
    """
    if is_kamisama(person):
        return "Kotodama Admin"
    return person.get('email', 'unknown')


# ── Vessel-Level Gates ──────────────────────────────────────────────────────

def require_tenant_permission(identity_type: str = None, require_owner: bool = False, require_finance: bool = False):
    """Decorator factory for vessel route access control.

    Validates person_id in session, looks up active identity in g.tenant,
    optionally checks identity_type and permission flags (owner, finance).

    Args:
        identity_type: if set, person must have this identity_type (e.g. 'teacher', 'admin')
        require_owner: if True, person must be is_owner=1
        require_finance: if True, person must be can_view_finances=1

    Returns:
        Decorator that gates access (redirects to login if no session; 403 if identity check fails)
    """
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            person_id = session.get('vessel_person_id')
            if not person_id:
                from flask import redirect, url_for, request
                return redirect(url_for('vessel.login', next=request.path))

            tenant = getattr(g, 'tenant', None)
            if not tenant:
                abort(404)

            from database import fetch_one
            identity = fetch_one(
                "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?",
                (person_id, tenant['slug'])
            )
            if not identity:
                abort(403)
            if identity_type and identity['identity_type'] != identity_type:
                abort(403)
            if require_owner and not identity['is_owner']:
                abort(403)
            if require_finance and not identity['can_view_finances']:
                abort(403)

            g.current_identity = identity
            return f(*args, **kwargs)
        return decorated
    return decorator
