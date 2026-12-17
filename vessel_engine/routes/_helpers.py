"""vessel_engine/routes/_helpers.py — Shared route-layer helpers.

Extracted from vessel_engine/routes_old.py so that all sub-modules can import
a single canonical implementation rather than duplicating it.
"""

from flask import g
from vessel_engine.staff_roles import ADMIN_TYPES

# ─────────────────────────────────────────────────────────────
# Role-switch constants
# ─────────────────────────────────────────────────────────────
_CAN_SWITCH: set[str] = {'owner'} | ADMIN_TYPES
# Roles only a vessel owner may hand out (a manager cannot create another one)
OWNER_ONLY_IDENTITIES: set[str] = set(ADMIN_TYPES)


def _actor() -> tuple[str, str, str]:
    """Return (email, full_name, role) for the currently authenticated person.

    Safe to call inside any @require_vessel_auth route — g.current_person and
    g.current_identity are guaranteed to be set by the decorator.

    Returns:
        Tuple of (actor_email, actor_name, actor_role) strings. Empty strings
        on any unexpected missing state so log_action never raises.
    """
    p = getattr(g, 'current_person', None) or {}
    i = getattr(g, 'current_identity', None) or {}
    return (
        p.get('email', ''),
        p.get('full_name', ''),
        i.get('identity_type', ''),
    )


def _may_assign_identity(identity_type: str) -> bool:
    """Return True if the signed-in user may create members with this identity.

    Student and teacher can be created by owners and admin staff; an admin (manager)
    only by an owner. Checks the real owner flag, which a role preview never clears.
    """
    if identity_type in OWNER_ONLY_IDENTITIES:
        return bool((getattr(g, 'current_identity', None) or {}).get('is_owner'))
    return True


def _can_switch_view(identity: dict) -> bool:
    """Return True if this identity is allowed to switch role-views.

    Owners always can. Stage managers (BigYes admins) also can so they can
    preview teacher/student experience without a separate owner account.
    Uses g.original_identity_type so the check still works while already
    previewing another role (identity_type may be overridden in session).

    Args:
        identity: Current identity dict (from g.current_identity).

    Returns:
        bool: True if the identity may use the scene-switcher.
    """
    if identity.get('is_owner'):
        return True
    # Use the real identity type from the DB, not the session-switched one
    real_type = getattr(g, 'original_identity_type', identity.get('identity_type', ''))
    return real_type in _CAN_SWITCH


# ---------------------------------------------------------------------------
# Role preview: an owner / stage manager previewing "Teacher" or "Student" sees only the
# pages that role really has (ImprovazApp). Everything else bounces to that role's home.
# ---------------------------------------------------------------------------
_PREVIEW_COMMON = ('/login', '/logout', '/forgot-password', '/reset-password', '/privacy', '/privacy-policy',
                   '/set-locale', '/switch-role', '/switch-view', '/profile', '/settings', '/static')
# WHY /attendance and /showcases: the teacher sidebar and the Ensemble Room button link to them, and the
# routes already scope a teacher to their own classes. Leaving them out bounced "Open attendance" back to the Ensemble Room.
_PREVIEW_TEACHER = _PREVIEW_COMMON + ('/ensemble-room', '/attendance', '/showcases',
                                      '/backstage/class-reports', '/backstage/scene-library')
# Students (and a previewed student) may use the Prize Draw page; teachers have no points to spend.
_PREVIEW_STUDENT = _PREVIEW_COMMON + ('/redeem-points',)
_PREVIEW_HOME = {'teacher': '/ensemble-room', 'student': '/profile'}


def preview_redirect(role: str, path: str):
    """Where a previewed teacher/student should be sent for `path`, or None when the page is theirs."""
    allowed = {'teacher': _PREVIEW_TEACHER, 'student': _PREVIEW_STUDENT}.get(role)
    if allowed is None or path.startswith('/api/'):
        return None
    for prefix in allowed:
        if path == prefix or path.startswith(prefix.rstrip('/') + '/'):
            return None
    return _PREVIEW_HOME[role]
