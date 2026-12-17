"""vessel_engine/db/staff_exempt.py — admin staff (manager / stage_manager) and owners never pay for their own seat (owner, 2026-11-12).

Decided by the account's REAL role on the platform (identities), never the role an owner is previewing
in the switcher. Their guests are not exempt: guests keep paying at the door, with their own Free toggle.
"""
from database import fetch_all
from vessel_engine.db._helpers import _db, _p
from vessel_engine.staff_roles import ADMIN_TYPES



def exempt_client_ids(tenant: dict) -> set:
    """Roster ids (by email) of this vessel's owners and admin staff."""
    slug = tenant.get("vessel_slug") or tenant["slug"]
    emails = {(r["email"] or "").strip().lower() for r in fetch_all(
        "SELECT p.email FROM identities i JOIN persons p ON p.id = i.person_id "
        "WHERE i.tenant_slug = ? AND (i.is_owner = 1 OR i.identity_type IN (?, ?))", (slug, *sorted(ADMIN_TYPES)))}
    emails.discard("")
    if not emails:
        return set()
    db, p = _db(tenant), _p(tenant)
    return {r["id"] for r in db.execute(f"SELECT id, lower(email) AS e FROM {p}_clients") if r["e"] in emails}
