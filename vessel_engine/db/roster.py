# ── Roster Domain ───────────────────────────────────────────────────────────
"""Vessel client / trainer CRUD and soft-delete lifecycle.

Covers: clients, trainers, extended user profiles, bulk soft-delete / restore,
and the soft-deleted-record revival helpers used during CSV import collisions.
"""
import uuid
from datetime import datetime, timedelta, timezone

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p, _table_exists, _ensure_soft_delete_cols
from vessel_engine.staff_roles import is_admin_type


# ── Clients / Members / Students ────────────────────────────────────────────

def get_clients(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return non-trainer vessel members, ordered by created_at DESC.

    Args:
        tenant:           Vessel tenant dict.
        include_inactive: Include is_active=0 rows when True.
    Returns:
        List of row dicts excluding soft-deleted records.
    """
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    sql = f"SELECT * FROM {p}_clients WHERE identity != 'trainer' AND deleted_at IS NULL"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY created_at DESC"
    return fetch_all(sql, db=db)


def get_client(tenant: dict, client_id: str) -> dict | None:
    """Return a single client row by UUID, or None if not found.

    Args:
        tenant:    Vessel tenant dict.
        client_id: UUID of the client row.
    Returns:
        Row dict or None.
    """
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_clients WHERE id = ?", (client_id,), db=db)


def create_client(tenant: dict, full_name: str, email: str = None,
                  phone: str = None, notes: str = None,
                  trainer_id: str = None) -> str:
    """Insert a new client row and return the generated UUID.

    Args:
        tenant:     Vessel tenant dict.
        full_name:  Display name.
        email:      Optional contact email.
        phone:      Optional contact phone.
        notes:      Optional free-text notes.
        trainer_id: Optional assigned trainer UUID.
    Returns:
        UUID string of the created row.
    """
    p, db = _p(tenant), _db(tenant)
    client_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, notes, trainer_id) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (client_id, full_name, email, phone, notes, trainer_id), db=db
    )
    return client_id


def update_client(tenant: dict, client_id: str, **fields) -> None:
    """Update a subset of client fields by UUID.

    Args:
        tenant:    Vessel tenant dict.
        client_id: UUID of the target row.
        **fields:  Keyword args restricted to the allowed column set.
    """
    p, db = _p(tenant), _db(tenant)
    allowed = {'full_name', 'email', 'phone', 'notes', 'is_active', 'trainer_id', 'identity', 'points', 'bio'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_clients SET {set_clause} WHERE id = ?",
        (*fields.values(), client_id), db=db
    )


# ── Trainers ─────────────────────────────────────────────────────────────────

def get_trainers(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return rows with identity='trainer', ordered by full_name.

    Args:
        tenant:           Vessel tenant dict.
        include_inactive: Include inactive trainers when True.
    Returns:
        List of trainer row dicts; empty list if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_clients WHERE identity = 'trainer'"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY full_name"
    try:
        return fetch_all(sql, db=db)
    except Exception:
        return []


def create_trainer(tenant: dict, full_name: str, email: str = None,
                   phone: str = None, bio: str = None) -> str:
    """Insert a trainer row and return the generated UUID.

    Args:
        tenant:    Vessel tenant dict.
        full_name: Display name.
        email:     Optional contact email.
        phone:     Optional contact phone.
        bio:       Optional biography text.
    Returns:
        UUID string of the created row.
    """
    p, db = _p(tenant), _db(tenant)
    trainer_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, bio, identity, role_type) "
        f"VALUES (?, ?, ?, ?, ?, 'trainer', 'Trainer')",
        (trainer_id, full_name, email, phone, bio), db=db
    )
    return trainer_id


# ── Extended User Profile ────────────────────────────────────────────────────

def get_clients_as_users(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return client rows shaped into the user-list dict the admin UI expects.

    Joins enrollment data and derives initials, avatar tint, level, and team
    labels from the identity and role_type columns.

    Args:
        tenant:           Vessel tenant dict.
        include_inactive: Include inactive members when True.
    Returns:
        List of user dicts with UI-ready keys (initials, tint, enrolled_classes…).
    """
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    sql = f"SELECT * FROM {p}_clients WHERE deleted_at IS NULL"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY full_name"
    rows = fetch_all(sql, db=db)

    enrollments_by_client: dict[str, list] = {}
    if _table_exists(db, f'{p}_enrollments') and _table_exists(db, f'{p}_classes'):
        for row in fetch_all(
            f"SELECT e.client_id, c.id AS class_id, c.name AS class_name "
            f"FROM {p}_enrollments e JOIN {p}_classes c ON c.id = e.class_id",
            db=db
        ):
            enrollments_by_client.setdefault(row['client_id'], []).append(
                {'id': row['class_id'], 'title': row['class_name']}
            )

    palette = [
        ['#FBBF24', '#F472B6'], ['#818CF8', '#FBBF24'],
        ['#34D399', '#FBBF24'], ['#FB7185', '#FBBF24'],
        ['#60A5FA', '#FBBF24'], ['#A78BFA', '#FBBF24'],
    ]
    users = []
    for i, row in enumerate(rows):
        full_name = row.get('full_name') or ''
        parts = full_name.split()
        initials = (
            (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2
            else (full_name[:2].upper() if full_name else '??')
        )
        identity = row.get('identity') or 'student'
        role_type = row.get('role_type') or 'Patron'
        if is_admin_type(identity):
            level, team = 'SM', 'Admin'
        elif identity == 'teacher':
            level, team = 'INST', 'Teacher'
        else:
            level, team = 'L1', 'Student'

        users.append({
            'id':                        row['id'],
            'name':                      full_name,
            'full_name':                 full_name,
            'email':                     row.get('email') or '',
            'identity':                  identity,
            'role_type':                 role_type,
            'level':                     level,
            'team':                      team,
            'status':                    'Active' if row.get('is_active', 1) else 'Inactive',
            'is_active':                 bool(row.get('is_active', 1)),
            'is_volunteer':              bool(row.get('is_volunteer', 0)),
            'points':                    row.get('points') or 0,
            'yes_and_points':            row.get('points') or 0,
            'bio':                       row.get('bio') or '',
            'meetup_name':               row.get('meetup_name') or '',
            'can_view_finances':         bool(row.get('can_view_finances', 0)),
            'must_change_password':      bool(row.get('must_change_password', 0)),
            'password_change_requested': bool(row.get('password_change_requested', 0)),
            'initials':                  initials,
            'tint':                      palette[i % len(palette)],
            'enrolled_classes':          enrollments_by_client.get(row['id'], []),
            'lastShow':                  '—',
            'avatar':                    '',
            'joined_at':                 row.get('created_at') or '',
        })
    return users


def update_client_extended(tenant: dict, client_id: str, **fields) -> None:
    """Update the extended field set on a client row (profile + payment meta).

    Args:
        tenant:    Vessel tenant dict.
        client_id: UUID of the target row.
        **fields:  Keyword args restricted to the extended allowed column set.
    """
    p, db = _p(tenant), _db(tenant)
    allowed = {
        'full_name', 'email', 'phone', 'notes', 'is_active',
        'identity', 'role_type', 'is_volunteer', 'points', 'bio',
        'can_view_finances', 'must_change_password', 'password_change_requested',
        'payment_status', 'next_payment_due', 'sessions_purchased', 'monthly_fee',
    }
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_clients SET {set_clause} WHERE id = ?",
        (*fields.values(), client_id), db=db
    )


# ── Soft-Delete / Restore ────────────────────────────────────────────────────

def soft_delete_members_bulk(tenant: dict, ids: list[str]) -> int:
    """Mark members as soft-deleted with a 24-hour restorable window.

    Args:
        tenant: Vessel tenant dict.
        ids:    List of client UUIDs to soft-delete.
    Returns:
        Number of rows marked deleted.
    """
    if not ids:
        return 0
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    until = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(timespec='seconds')
    placeholders = ','.join('?' * len(ids))
    execute(
        f"UPDATE {p}_clients SET deleted_at = ?, restorable_until = ? WHERE id IN ({placeholders})",
        (now, until, *ids), db=db
    )
    return len(ids)


def restore_bulk(tenant: dict, entity_type: str, ids: list[str]) -> int:
    """Clear soft-delete flags within the 24-hour restorable window.

    Args:
        tenant:      Vessel tenant dict.
        entity_type: Must be 'member' — shows/classes use hard delete.
        ids:         List of client UUIDs to restore.
    Returns:
        Number of rows targeted, or 0 if window expired or type unknown.
    """
    if not ids or entity_type != 'member':
        return 0
    p, db = _p(tenant), _db(tenant)
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    placeholders = ','.join('?' * len(ids))
    execute(
        f"UPDATE {p}_clients SET deleted_at = NULL, restorable_until = NULL "
        f"WHERE id IN ({placeholders}) AND restorable_until >= ?",
        (*ids, now), db=db
    )
    return len(ids)


# ── Soft-Delete Revival (CSV import collision recovery) ──────────────────────

def revive_soft_deleted_client(tenant: dict, email: str) -> str | None:
    """Clear soft-delete flags on a matching vessel client row.

    Intercepts user-creation collisions: if the email exists in {prefix}_clients
    with deleted_at NOT NULL, revives the record and returns its ID for further
    attribute updates.

    Args:
        tenant: Vessel tenant dict.
        email:  E-mail address to match against soft-deleted records.
    Returns:
        Client UUID of the revived record, or None if no match found.
    """
    if not email:
        return None
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    client = fetch_one(
        f"SELECT id FROM {p}_clients WHERE email = ? AND deleted_at IS NOT NULL",
        (email,), db=db
    )
    if not client:
        return None
    execute(
        f"UPDATE {p}_clients SET deleted_at = NULL, restorable_until = NULL, is_active = 1 "
        f"WHERE email = ?",
        (email,), db=db
    )
    return client['id']


def revive_and_overwrite_soft_deleted_client(
    tenant: dict,
    email: str,
    full_name: str,
    role_type: str,
    identity: str,
) -> str | None:
    """Secondary revival path for IntegrityError collisions during CSV import.

    Called inside an ``except sqlite3.IntegrityError`` block when the pre-scan
    ``revive_soft_deleted_client`` misses a collision — e.g. due to
    connection-isolation edge cases or an expired restorable window.
    Only targets rows with ``deleted_at IS NOT NULL``; returns None for active
    collisions so the caller can fall through to its skip logic.

    Args:
        tenant:    Vessel tenant dict.
        email:     E-mail to match against soft-deleted rows.
        full_name: Display name from the uploaded CSV/XLSX row.
        role_type: Role-type string from the uploaded CSV/XLSX row.
        identity:  Identity flag from the uploaded CSV/XLSX row.
    Returns:
        Client UUID of the revived row, or None if no soft-deleted match found.
    """
    if not email:
        return None
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    # LOWER() on both sides prevents casing differences bypassing the interception.
    client = fetch_one(
        f"SELECT id FROM {p}_clients "
        f"WHERE LOWER(email) = LOWER(?) AND deleted_at IS NOT NULL",
        (email,), db=db
    )
    if not client:
        return None
    # Atomic purge + attribute overwrite in one UPDATE so the roster reflects
    # the full revival state immediately after commit.
    execute(
        f"UPDATE {p}_clients "
        f"SET deleted_at      = NULL, "
        f"    restorable_until = NULL, "
        f"    is_active        = 1, "
        f"    full_name        = ?, "
        f"    role_type        = ?, "
        f"    identity         = ? "
        f"WHERE id = ?",
        (full_name, role_type, identity, client['id']), db=db
    )
    return client['id']
