"""vessel_engine/modules/multi_branch/web.py — the current branch for the signed-in person.

Wraps access.py for a Flask request: finds the person's client row, remembers their chosen
branch in the session (one key per vessel), and caches the answer on `g` for the request.
Templates get it as `branch_context` (see renderer.py); later routes use
`current_branch()` and `require_branch_manager()`.
"""
from flask import abort, g, session

from database import fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.multi_branch import access

_SESSION_PREFIX = "branch:"
_G_KEY = "_branch_context"


def _session_key() -> str:
    return f"{_SESSION_PREFIX}{g.tenant['vessel_slug']}"


def my_client_id() -> str:
    """The signed-in person's client id in this vessel, or '' when they have none."""
    email = (getattr(g, "current_person", None) or {}).get("email") or ""
    if not email:
        return ""
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE email = ? AND deleted_at IS NULL",
                    (email,), db=_db(g.tenant))
    return (row or {}).get("id", "")


def _who() -> tuple[dict, str, str]:
    identity = getattr(g, "current_identity", None) or {}
    return identity, my_client_id(), getattr(g, "original_identity_type", "") or None


def branch_context() -> dict:
    """{branches, current, can_manage_current, show_switcher} for this request (cached)."""
    cached = getattr(g, _G_KEY, None)
    if cached is not None:
        return cached
    identity, client_id, original = _who()
    visible = access.visible_branches(g.tenant, identity, client_id, original)
    current = access.resolve_current(visible, session.get(_session_key()))
    context = {
        "branches": visible,
        "current": current,
        "can_manage_current": bool(current) and access.can_manage(
            g.tenant, identity, client_id, current["id"], original),
        "show_switcher": len(visible) > 1,
    }
    setattr(g, _G_KEY, context)
    return context


def current_branch() -> dict | None:
    return branch_context()["current"]


def choose_branch(branch_id: str) -> dict | None:
    """Remember a branch the person may see; returns it, or None when not allowed."""
    allowed = next((b for b in branch_context()["branches"] if b["id"] == branch_id), None)
    if allowed:
        session[_session_key()] = branch_id
        setattr(g, _G_KEY, None)
    return allowed


def require_branch_manager(branch_id: str) -> None:
    """Abort 403 unless the signed-in person may run this branch."""
    identity, client_id, original = _who()
    if not access.can_manage(g.tenant, identity, client_id, branch_id, original):
        abort(403)
