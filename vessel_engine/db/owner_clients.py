"""vessel_engine/db/owner_clients.py — every vessel owner is a listed member from their first visit.

Owners are platform accounts, not roster rows, so before this an owner who never opened the role
switcher was a "ghost": absent from Performers, class lists and messaging. The switcher already creates
the row lazily; this does it up front, once, and never touches an existing row.
"""
import uuid

from database import fetch_all

from vessel_engine.db._helpers import _db, _p

OWNER_IDENTITY = "stage_manager"
OWNER_ROLE_TYPE = "Company_Player"


def ensure_owner_listed(tenant: dict, person: dict) -> bool:
    """Insert a roster row for the owner when none exists for their email. True when one was added.

    An existing row (even a deactivated or soft-deleted one) is left exactly as it is.
    """
    email = (person.get("email") or "").strip()
    if not email:
        return False
    db, p = _db(tenant), _p(tenant)
    if db.execute(f"SELECT 1 FROM {p}_clients WHERE lower(email) = lower(?)", (email,)).fetchone():
        return False
    name = person.get("full_name") or email.split("@")[0].replace(".", " ").title()
    db.execute(
        f"INSERT INTO {p}_clients (id, full_name, email, identity, role_type, is_volunteer, points, "
        f"must_change_password, is_active, created_at) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 1, CURRENT_TIMESTAMP)",
        (str(uuid.uuid4()), name, email, OWNER_IDENTITY, OWNER_ROLE_TYPE))
    db.commit()
    return True


def ensure_vessel_owners_listed(tenant: dict) -> int:
    """List every owner of this vessel (from the platform identities); returns how many rows were added."""
    owners = fetch_all(
        "SELECT p.email, p.full_name FROM identities i JOIN persons p ON p.id = i.person_id "
        "WHERE i.tenant_slug = ? AND i.is_owner = 1 AND p.is_active = 1",
        (tenant.get("vessel_slug") or tenant["slug"],))
    return sum(ensure_owner_listed(tenant, dict(o)) for o in owners)
