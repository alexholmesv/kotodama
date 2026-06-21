"""vessel_engine/routes/_helpers.py — Shared route-layer helpers.

Extracted from vessel_engine/routes_old.py so that all sub-modules can import
a single canonical implementation rather than duplicating it.
"""

from flask import g

# ─────────────────────────────────────────────────────────────
# Role-switch constants
# ─────────────────────────────────────────────────────────────
_CAN_SWITCH: set[str] = {'owner', 'stage_manager'}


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
