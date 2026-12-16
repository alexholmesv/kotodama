"""vessel_engine/db/owner_clients.py — every vessel owner is a listed member from their first visit.

Owners are platform accounts, not roster rows, so before this an owner who never opened the role
switcher was a "ghost": absent from Performers, class lists and messaging. The switcher already creates
the row lazily; this does it up front, once, and never touches an existing row.

The one exception is the demo owner (see test_accounts.is_demo_owner): that account is kept active and
enrolled in every active class, so it can show every screen in every role view.
"""
import uuid

from database import fetch_all

from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.schedule import get_classes
from vessel_engine.staff_roles import admin_identity

OWNER_ROLE_TYPE = "Company_Player"
MEMBER_VIEWS = ("student", "teacher")   # views whose name is also the roster identity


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
        (str(uuid.uuid4()), name, email, admin_identity(tenant), OWNER_ROLE_TYPE))
    db.commit()
    return True


def ensure_vessel_owners_listed(tenant: dict) -> int:
    """List every owner of this vessel (from the platform identities); returns how many rows were added."""
    owners = fetch_all(
        "SELECT p.email, p.full_name FROM identities i JOIN persons p ON p.id = i.person_id "
        "WHERE i.tenant_slug = ? AND i.is_owner = 1 AND p.is_active = 1",
        (tenant.get("vessel_slug") or tenant["slug"],))
    return sum(ensure_owner_listed(tenant, dict(o)) for o in owners)


def ensure_demo_member(tenant: dict, person: dict, view_role: str | None = None) -> int:
    """Keep the demo owner an active member of every active class. Returns how many enrolments were added.

    `view_role` (the view just switched to) becomes the roster identity, so screens that filter by
    role include the account. Without it the identity is left as it is.
    """
    ensure_owner_listed(tenant, person)
    db, p = _db(tenant), _p(tenant)
    row = db.execute(f"SELECT id FROM {p}_clients WHERE lower(email) = lower(?)",
                     ((person.get("email") or "").strip(),)).fetchone()
    if not row:
        return 0
    _revive(db, p, row[0])
    if view_role:
        identity = view_role if view_role in MEMBER_VIEWS else admin_identity(tenant)
        db.execute(f"UPDATE {p}_clients SET identity = ? WHERE id = ?", (identity, row[0]))
    added = _enrol_in_all_classes(tenant, row[0])
    db.commit()
    return added


def _revive(db, p: str, client_id: str) -> None:
    """Make a deactivated or soft-deleted roster row usable again."""
    db.execute(f"UPDATE {p}_clients SET is_active = 1 WHERE id = ?", (client_id,))
    columns = {c[1] for c in db.execute(f"PRAGMA table_info({p}_clients)").fetchall()}
    if "deleted_at" in columns:
        db.execute(f"UPDATE {p}_clients SET deleted_at = NULL, restorable_until = NULL WHERE id = ?", (client_id,))


def _enrol_in_all_classes(tenant: dict, client_id: str) -> int:
    """Add the missing enrolments in active classes (the caller commits)."""
    db, p = _db(tenant), _p(tenant)
    enrolled = {r[0] for r in db.execute(
        f"SELECT class_id FROM {p}_enrollments WHERE client_id = ?", (client_id,)).fetchall()}
    missing = [(str(uuid.uuid4()), client_id, c["id"]) for c in get_classes(tenant) if c["id"] not in enrolled]
    db.executemany(f"INSERT INTO {p}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)", missing)
    return len(missing)
