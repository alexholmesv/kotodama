"""Class enrolment: who is in a class, who could join, and bulk add / remove."""
import uuid

from vessel_engine.db._helpers import _db, _p
from vessel_engine.staff_roles import ROSTER_TYPES
from vessel_engine.db.roster import get_clients_as_users

# Who can be put into a class (the same people the Classes page offers).
ENROLLABLE_IDENTITIES = ROSTER_TYPES


# ── Reads ────────────────────────────────────────────────────
def _brief(user: dict) -> dict:
    return {'id': user['id'], 'name': user['name'], 'identity': user['identity']}


def get_class_students(tenant: dict, class_id: str) -> dict:
    """Split the active roster around one class.

    Args:
        tenant:   Vessel tenant dict.
        class_id: UUID of the class.
    Returns:
        {"enrolled": [...], "available": [...]}, each item {id, name, identity}, name order.
        `enrolled` holds every active member of the class (matching the Classes table count);
        `available` holds the enrollable members who are not in it.
    """
    enrolled, available = [], []
    for user in get_clients_as_users(tenant):
        if any(c['id'] == class_id for c in user['enrolled_classes']):
            enrolled.append(_brief(user))
        elif user['identity'] in ENROLLABLE_IDENTITIES:
            available.append(_brief(user))
    return {'enrolled': enrolled, 'available': available}


# ── Writes ───────────────────────────────────────────────────
def enroll_students(tenant: dict, class_id: str, client_ids: list[str]) -> None:
    """Enrol several members at once, in one transaction.

    The caller passes only ids that are not enrolled yet (see get_class_students).
    """
    db, p = _db(tenant), _p(tenant)
    with db:
        db.executemany(
            f"INSERT OR IGNORE INTO {p}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
            [(str(uuid.uuid4()), client_id, class_id) for client_id in client_ids])


def remove_students(tenant: dict, class_id: str, client_ids: list[str]) -> None:
    """Remove several members from a class, in one transaction. Attendance history is kept."""
    db, p = _db(tenant), _p(tenant)
    with db:
        db.executemany(
            f"DELETE FROM {p}_enrollments WHERE class_id = ? AND client_id = ?",
            [(class_id, client_id) for client_id in client_ids])
