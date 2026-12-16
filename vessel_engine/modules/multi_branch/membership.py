"""vessel_engine/modules/multi_branch/membership.py — who trains in, and who runs, each branch.

Two link tables with the same shape (see db.py): `branch_members` (a member trains in the
branch) and `branch_staff` (a manager may run the branch). Owners run every branch and need
no staff rows; that rule lives with access resolution (22.1.2), not here.
Adding an existing link or removing a missing one is a no-op, so callers can repeat safely.
"""
from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.multi_branch import validation as v
from vessel_engine.modules.multi_branch.db import ensure_schema, get_branch

MEMBERS = "branch_members"
STAFF = "branch_staff"
_LINK_TABLES = (MEMBERS, STAFF)


def _check_client(tenant: dict, client_id: str) -> None:
    row = fetch_one(f"SELECT id FROM {_p(tenant)}_clients WHERE id = ? AND deleted_at IS NULL",
                    (client_id,), db=_db(tenant))
    if row is None:
        raise v.BranchNotFoundError("Member not found.")


def _table(link: str) -> str:
    if link not in _LINK_TABLES:
        raise ValueError(f"Unknown branch link '{link}'")
    return link


def add_link(tenant: dict, link: str, branch_id: str, client_id: str, added_by: str = None) -> None:
    """Link a client to a branch as member or staff.

    Raises:
        BranchNotFoundError: unknown branch or client (or a deleted client).
        BranchError: the branch is inactive.
    """
    table = _table(link)
    branch = get_branch(tenant, branch_id)
    if not branch["active"]:
        raise v.BranchError("This dojo is inactive.")
    _check_client(tenant, client_id)
    db = _db(tenant)
    db.execute(f"INSERT OR IGNORE INTO {_p(tenant)}_{table} (branch_id, client_id, added_by) "
               f"VALUES (?, ?, ?)", (branch_id, client_id, added_by))
    db.commit()


def remove_link(tenant: dict, link: str, branch_id: str, client_id: str) -> None:
    """Remove a member or staff link; missing links are ignored."""
    table = _table(link)
    ensure_schema(tenant)
    db = _db(tenant)
    db.execute(f"DELETE FROM {_p(tenant)}_{table} WHERE branch_id = ? AND client_id = ?",
               (branch_id, client_id))
    db.commit()


def branches_of(tenant: dict, link: str, client_id: str, active_only: bool = True) -> list[dict]:
    """Branches a client is linked to (as member or staff), by name."""
    table = _table(link)
    ensure_schema(tenant)
    p = _p(tenant)
    active = "AND b.active = 1" if active_only else ""
    return fetch_all(
        f"SELECT b.* FROM {p}_branches b JOIN {p}_{table} l ON l.branch_id = b.id "
        f"WHERE l.client_id = ? {active} ORDER BY b.name COLLATE NOCASE", (client_id,), db=_db(tenant))


def clients_of(tenant: dict, link: str, branch_id: str) -> list[dict]:
    """Clients (not deleted) linked to a branch as member or staff, by name."""
    table = _table(link)
    get_branch(tenant, branch_id)
    p = _p(tenant)
    return fetch_all(
        f"SELECT c.id, c.full_name, c.email, c.identity, c.is_active, l.added_at "
        f"FROM {p}_clients c JOIN {p}_{table} l ON l.client_id = c.id "
        f"WHERE l.branch_id = ? AND c.deleted_at IS NULL ORDER BY c.full_name COLLATE NOCASE",
        (branch_id,), db=_db(tenant))
