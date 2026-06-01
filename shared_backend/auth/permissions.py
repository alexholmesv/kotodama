from functools import wraps
from flask import session, abort, g

_KAMISAMA_ROLE = 'kotodama_admin'
_KAMISAMA_NAME = 'KamiSama'


def is_kamisama(person: dict) -> bool:
    return (
        person.get('role') == _KAMISAMA_ROLE
        and person.get('full_name') == _KAMISAMA_NAME
    )


def require_kamisama(f):
    """Route decorator: gate access to KamiSama admin only."""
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


def block_kamisama_mutation(target_person: dict):
    """
    Raise PermissionError when vessel-level code attempts to mutate a KamiSama record.
    Called by any vessel user-management operation before executing writes.
    """
    if is_kamisama(target_person):
        raise PermissionError(
            "KamiSama accounts are immutable. Vessel-level operations cannot modify platform authority."
        )


def get_audit_actor(person: dict) -> str:
    """
    Returns the masked system identity for audit log writes.
    KamiSama actions are recorded under 'Kotodama Admin' to preserve shadow isolation.
    """
    if is_kamisama(person):
        return "Kotodama Admin"
    return person.get('email', 'unknown')


def require_tenant_permission(identity_type: str = None, require_owner: bool = False, require_finance: bool = False):
    """
    Decorator factory for vessel route access control.
    Validates the current session person holds an active identity in g.tenant.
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
