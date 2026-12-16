"""vessel_engine/modules/multi_branch/access.py — which branches a person may see and run.

Rules (Phase 22.1.2, decided with Alex 2026-12-16):
  - Owners (identities.is_owner) see and run every active branch.
  - Staff (STAFF_IDENTITIES) run the branches they are assigned in `branch_staff`, and also
    see the branches they train in (`branch_members`).
  - Everyone else sees only the branches they train in.
The current branch is the person's own choice when it is still allowed, otherwise their
first allowed branch by name (a member of one dojo always lands in it). No Flask here:
callers pass the identity and client id, so the rules are easy to test. Request helpers: web.py.
"""
from vessel_engine.modules.multi_branch import db as bdb
from vessel_engine.modules.multi_branch import membership as m
from vessel_engine.staff_roles import ADMIN_TYPES

# Admin staff, from the engine's one list (DojoDesk shows `manager` as "Admin").
STAFF_IDENTITIES = ADMIN_TYPES


def is_owner(identity: dict) -> bool:
    return bool((identity or {}).get("is_owner"))


def is_staff(identity: dict, original_type: str = None) -> bool:
    """Staff by their real identity type (a role preview does not change it)."""
    kind = original_type or (identity or {}).get("identity_type", "")
    return kind in STAFF_IDENTITIES


def _by_name(branches) -> list[dict]:
    unique = {b["id"]: b for b in branches}
    return sorted(unique.values(), key=lambda b: b["name"].casefold())


def managed_branches(tenant: dict, identity: dict, client_id: str, original_type: str = None) -> list[dict]:
    """Active branches this person may run (empty for students)."""
    if is_owner(identity):
        return bdb.list_branches(tenant, active_only=True)
    if is_staff(identity, original_type) and client_id:
        return m.branches_of(tenant, m.STAFF, client_id)
    return []


def visible_branches(tenant: dict, identity: dict, client_id: str, original_type: str = None) -> list[dict]:
    """Active branches this person may see: the ones they run plus the ones they train in."""
    if is_owner(identity):
        return bdb.list_branches(tenant, active_only=True)
    trains_in = m.branches_of(tenant, m.MEMBERS, client_id) if client_id else []
    return _by_name(managed_branches(tenant, identity, client_id, original_type) + trains_in)


def can_manage(tenant: dict, identity: dict, client_id: str, branch_id: str, original_type: str = None) -> bool:
    return any(b["id"] == branch_id for b in managed_branches(tenant, identity, client_id, original_type))


def can_see(tenant: dict, identity: dict, client_id: str, branch_id: str, original_type: str = None) -> bool:
    return any(b["id"] == branch_id for b in visible_branches(tenant, identity, client_id, original_type))


def resolve_current(visible: list[dict], chosen_id: str = None) -> dict | None:
    """The chosen branch if it is still visible, else the first visible one, else None."""
    chosen = next((b for b in visible if b["id"] == chosen_id), None) if chosen_id else None
    return chosen or (visible[0] if visible else None)
