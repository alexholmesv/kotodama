"""vessel_engine/routes/_helpers.py — Shared route-layer helpers.

Extracted from vessel_engine/routes_old.py so that all sub-modules can import
a single canonical implementation rather than duplicating it.
"""

from flask import g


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
