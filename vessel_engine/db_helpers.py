"""
Tenant-aware DB helpers for the vessel engine.
All table names are built from schema_prefix (trusted internal value, never user input).
All parameter bindings use positional ? placeholders exclusively.
"""
import uuid
from datetime import datetime, timedelta, timezone
from database import get_tenant_db, fetch_one, fetch_all, execute
from vessel_engine.staff_roles import is_admin_type


def _db(tenant: dict):
    return get_tenant_db(tenant.get('vessel_slug') or tenant['slug'])


def _p(tenant: dict) -> str:
    """Return the table prefix for this vessel (stored in arcana_tier column)."""
    return tenant.get('arcana_tier') or tenant.get('schema_prefix', '')


def _ledger_table(tenant: dict) -> str:
    """Return the correct financial table name, supporting both old and new schema."""
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_wealth_tapestry'):
        return f'{p}_wealth_tapestry'
    return f'{p}_financial_ledger'


# ---------------------------------------------------------------------------
# Clients / Members / Students
# ---------------------------------------------------------------------------

def get_clients(tenant: dict, include_inactive: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    sql = f"SELECT * FROM {p}_clients WHERE identity != 'trainer' AND deleted_at IS NULL"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY created_at DESC"
    return fetch_all(sql, db=db)


def get_client(tenant: dict, client_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_clients WHERE id = ?", (client_id,), db=db)


def create_client(tenant: dict, full_name: str, email: str = None,
                  phone: str = None, notes: str = None,
                  trainer_id: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    client_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, notes, trainer_id) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (client_id, full_name, email, phone, notes, trainer_id), db=db
    )
    return client_id


def update_client(tenant: dict, client_id: str, **fields) -> None:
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


# ---------------------------------------------------------------------------
# Trainers (gym archetype)
# ---------------------------------------------------------------------------

def get_trainers(tenant: dict, include_inactive: bool = False) -> list[dict]:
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
    p, db = _p(tenant), _db(tenant)
    trainer_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, bio, identity, role_type) "
        f"VALUES (?, ?, ?, ?, ?, 'trainer', 'Trainer')",
        (trainer_id, full_name, email, phone, bio), db=db
    )
    return trainer_id


# ---------------------------------------------------------------------------
# Attendance (gym archetype)
# ---------------------------------------------------------------------------

def record_attendance(tenant: dict, client_id: str,
                      class_id: str = None, notes: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    att_id = str(uuid.uuid4())
    try:
        execute(
            f"INSERT INTO {p}_attendance (id, client_id, class_id, notes) VALUES (?, ?, ?, ?)",
            (att_id, client_id, class_id, notes), db=db
        )
        execute(
            f"UPDATE {p}_clients SET points = COALESCE(points, 0) + 1 WHERE id = ?",
            (client_id,), db=db
        )
    except Exception:
        pass
    return att_id


def get_attendance(tenant: dict, client_id: str = None, limit: int = 100) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    try:
        if client_id:
            return fetch_all(
                f"SELECT a.*, c.full_name as member_name, cl.name as class_name "
                f"FROM {p}_attendance a "
                f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
                f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
                f"WHERE a.client_id = ? ORDER BY a.checked_in_at DESC LIMIT ?",
                (client_id, limit), db=db
            )
        return fetch_all(
            f"SELECT a.*, c.full_name as member_name, cl.name as class_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
            f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
            f"ORDER BY a.checked_in_at DESC LIMIT ?",
            (limit,), db=db
        )
    except Exception:
        return []


def get_client_current_belt(tenant: dict, client_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_one(
            f"SELECT * FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
            (client_id,), db=db
        )
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

def _ensure_terms_schema(tenant: dict) -> None:
    """Create by_terms table and term_id column on by_classes if missing."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_terms (
            id   TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date   TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Add term_id column to by_classes if it doesn't exist yet
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({p}_classes)")}
    if 'term_id' not in cols:
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN term_id TEXT REFERENCES {p}_terms(id)")
    db.commit()


def get_terms(tenant: dict) -> list[dict]:
    """Return all terms ordered by start_date."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(f"SELECT * FROM {p}_terms ORDER BY start_date", db=db)


def upsert_term(tenant: dict, term_id: str, start_date: str, end_date: str) -> bool:
    """Update start/end dates for an existing term. Returns True if found."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_terms SET start_date=?, end_date=? WHERE id=?",
        (start_date, end_date, term_id), db=db
    )
    # Check if any row was updated
    changed = db.execute(f"SELECT changes()").fetchone()[0]
    return changed > 0


def seed_default_terms(tenant: dict) -> None:
    """Insert four default 2026 terms if the terms table is empty."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if db.execute(f"SELECT COUNT(*) FROM {p}_terms").fetchone()[0]:
        return  # already seeded
    defaults = [
        (f"{p}_term_winter",  'Winter 2026',  '2026-01-01', '2026-03-15'),
        (f"{p}_term_spring",  'Spring 2026',  '2026-03-16', '2026-06-30'),
        (f"{p}_term_summer",  'Summer 2026',  '2026-07-01', '2026-09-15'),
        (f"{p}_term_autumn",  'Autumn 2026',  '2026-09-16', '2026-12-31'),
    ]
    for tid, name, start, end in defaults:
        db.execute(
            f"INSERT OR IGNORE INTO {p}_terms (id, name, start_date, end_date) VALUES (?,?,?,?)",
            (tid, name, start, end)
        )
    db.commit()


# ---------------------------------------------------------------------------
# Classes / Schedule
# ---------------------------------------------------------------------------

def get_classes(tenant: dict, include_inactive: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_classes"
    sql += "" if include_inactive else " WHERE is_active = 1"
    sql += " ORDER BY schedule_day, schedule_time"
    return fetch_all(sql, db=db)


def get_class(tenant: dict, class_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_classes WHERE id = ?", (class_id,), db=db)


def create_class(tenant: dict, name: str, instructor: str = None,
                 schedule_day: str = None, schedule_time: str = None,
                 capacity: int = None) -> str:
    p, db = _p(tenant), _db(tenant)
    class_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_classes (id, name, instructor, schedule_day, schedule_time, capacity) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (class_id, name, instructor, schedule_day, schedule_time, capacity), db=db
    )
    return class_id


def update_class(tenant: dict, class_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {'name', 'title', 'instructor', 'instructor_id',
               'schedule_day', 'schedule_time', 'capacity', 'is_active',
               'term_id'}          # term assignment
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_classes SET {set_clause} WHERE id = ?",
        (*fields.values(), class_id), db=db
    )


def get_schedule_by_day(tenant: dict) -> dict[str, list]:
    classes = get_classes(tenant)
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    result = {d: [] for d in days}
    for c in classes:
        day = c.get('schedule_day')
        if day in result:
            result[day].append(c)
    return result


# ---------------------------------------------------------------------------
# Belt promotions (dojo archetype)
# ---------------------------------------------------------------------------

def get_belt_promotions(tenant: dict, limit: int = 20) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"""SELECT bp.*, c.full_name AS member_name
                FROM {p}_belt_promotions bp
                JOIN {p}_clients c ON c.id = bp.client_id
                ORDER BY bp.promoted_at DESC LIMIT ?""",
            (limit,), db=db
        )
    except Exception:
        return []


def record_promotion(tenant: dict, client_id: str, to_belt: str,
                     to_belt_color: str = None, to_belt_border: str = None,
                     instructor: str = None, notes: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    last = fetch_one(
        f"SELECT to_belt FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
        (client_id,), db=db
    )
    from_belt = last['to_belt'] if last else None
    promo_id = str(uuid.uuid4())
    execute(
        f"""INSERT INTO {p}_belt_promotions
            (id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (promo_id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes),
        db=db
    )
    return promo_id


def get_belt_distribution(tenant: dict) -> dict[str, int]:
    p, db = _p(tenant), _db(tenant)
    try:
        rows = fetch_all(
            f"""SELECT to_belt, COUNT(*) as cnt
                FROM {p}_belt_promotions
                WHERE id IN (
                    SELECT MAX(id) FROM {p}_belt_promotions GROUP BY client_id
                )
                GROUP BY to_belt""",
            db=db
        )
        return {r['to_belt']: r['cnt'] for r in rows}
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Financial ledger
# ---------------------------------------------------------------------------

def get_ledger(tenant: dict, limit: int = 100) -> list[dict]:
    db = _db(tenant)
    tbl = _ledger_table(tenant)
    return fetch_all(
        f"SELECT * FROM {tbl} ORDER BY recorded_at DESC LIMIT ?",
        (limit,), db=db
    )


def create_ledger_entry(tenant: dict, entry_type: str, category: str,
                        amount: float, description: str = None,
                        client_id: str = None) -> str:
    db = _db(tenant)
    tbl = _ledger_table(tenant)
    entry_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {tbl} (id, entry_type, category, amount, description, client_id) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (entry_id, entry_type, category, amount, description, client_id), db=db
    )
    return entry_id


def get_financial_kpi(tenant: dict) -> dict:
    db = _db(tenant)
    tbl = _ledger_table(tenant)

    def _sum(where: str, params: tuple = ()) -> float:
        row = fetch_one(
            f"SELECT COALESCE(SUM(amount), 0) AS v FROM {tbl} WHERE {where}",
            params, db=db
        )
        return row['v'] if row else 0.0

    total_revenue = _sum("entry_type = 'revenue'")
    total_expenses = _sum("entry_type = 'expense'")
    mrr = _sum("entry_type = 'revenue' AND category = 'subscription'")
    by_category = {cat: _sum("category = ?", (cat,))
                   for cat in ('subscription', 'one_time', 'inventory', 'overhead')}

    return {
        'total_revenue': total_revenue,
        'total_expenses': total_expenses,
        'net': total_revenue - total_expenses,
        'mrr': mrr,
        'by_category': by_category,
    }


# ---------------------------------------------------------------------------
# Dashboard aggregates
# ---------------------------------------------------------------------------

def get_dashboard_stats(tenant: dict) -> dict:
    p, db = _p(tenant), _db(tenant)

    def _count(table_suffix: str, where: str = "1=1") -> int:
        row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_{table_suffix} WHERE {where}", db=db)
        return row['cnt'] if row else 0

    total_clients = _count('clients', 'is_active = 1')
    active_classes = _count('classes', 'is_active = 1')
    mrr = get_financial_kpi(tenant)['mrr']

    return {
        'total_students': total_clients,
        'active_members': total_clients,
        'active_classes': active_classes,
        'classes_this_week': active_classes,
        'mrr': mrr,
        'month_revenue': mrr,
        'promotions_ytd': _count('belt_promotions') if _table_exists(db, f'{_p(tenant)}_belt_promotions') else 0,
    }


def _table_exists(db, table_name: str) -> bool:
    row = fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,), db=db
    )
    return row is not None


def _ensure_soft_delete_cols(db, table_name: str) -> None:
    """Idempotently add deleted_at / restorable_until columns to a table.

    SQLite does not support ADD COLUMN IF NOT EXISTS, so we catch the
    OperationalError raised when the column already exists.
    """
    for col in ('deleted_at', 'restorable_until'):
        try:
            execute(f"ALTER TABLE {table_name} ADD COLUMN {col} TIMESTAMP", db=db)
        except Exception:
            pass  # column already present


# ---------------------------------------------------------------------------
# Bulk soft-delete + restore (24-hour undo window)
# ---------------------------------------------------------------------------

def soft_delete_members_bulk(tenant: dict, ids: list[str]) -> int:
    """Soft-delete members by marking deleted_at and a 24-hour restorable_until window.

    Args:
        tenant: Vessel tenant dict.
        ids:    List of client UUIDs to soft-delete.

    Returns:
        Number of rows marked.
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
    """Clear soft-delete flags on members within the 24-hour restorable window.

    Args:
        tenant:      Vessel tenant dict.
        entity_type: Must be 'member' (shows/classes use hard delete).
        ids:         List of client UUIDs to restore.

    Returns:
        Number of rows targeted, or 0 if window has expired or type unknown.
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


def revive_soft_deleted_client(tenant: dict, email: str) -> str | None:
    """Clear soft-delete flags on a vessel client row if email matches soft-deleted record.

    Intercepts user creation collisions: if email exists in the vessel's {prefix}_clients
    table with deleted_at NOT NULL, revives the record by clearing soft-delete flags,
    resetting is_active = 1, and returning the revived client ID for further updates.

    Args:
        tenant: Vessel tenant dict.
        email:  E-mail address to match against soft-deleted records.

    Returns:
        Client ID of the revived record, or None if no soft-deleted match found.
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

    # Clear soft-delete flags and force active state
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
    """Rescue path for IntegrityError collisions: purge soft-delete state and
    overwrite all CSV-sourced attributes on the matching vessel client row.

    Intended as a secondary interception layer called inside an
    ``except sqlite3.IntegrityError`` block when the pre-scan
    ``revive_soft_deleted_client`` pre-check misses a collision — e.g. due to
    connection-isolation edge cases or a UNIQUE constraint blocking a row whose
    ``deleted_at`` is set but whose restorable window has expired.

    Only targets rows with ``deleted_at IS NOT NULL``.  If the collision is an
    unambiguously active record (``deleted_at IS NULL``), returns ``None``
    without side effects so the caller can fall through to its skip logic.

    Args:
        tenant:    Vessel tenant dict (provides prefix and DB connection).
        email:     E-mail address to match against soft-deleted client rows.
        full_name: Display name sourced from the uploaded CSV/XLSX row.
        role_type: Role-type string sourced from the uploaded CSV/XLSX row.
        identity:  Identity flag sourced from the uploaded CSV/XLSX row.

    Returns:
        Client UUID of the revived and attribute-overwritten record, or
        ``None`` when no soft-deleted row matches the given email.
    """
    if not email:
        return None

    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')

    # Locate the soft-deleted collision target — LOWER() on both sides prevents
    # casing differences from bypassing the interception.
    client = fetch_one(
        f"SELECT id FROM {p}_clients "
        f"WHERE LOWER(email) = LOWER(?) AND deleted_at IS NOT NULL",
        (email,), db=db
    )
    if not client:
        # No soft-deleted record — caller must treat this as an active collision.
        return None

    # Atomic purge + attribute overwrite in a single UPDATE statement so the
    # roster view reflects the full revival state immediately after commit.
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


# ---------------------------------------------------------------------------
# Shows & Show Types
# ---------------------------------------------------------------------------

def get_show_types(tenant: dict) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_show_types'):
        return []
    return fetch_all(f"SELECT * FROM {p}_show_types ORDER BY title", db=db)


def get_shows(tenant: dict, upcoming_only: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_shows'):
        return []
    if upcoming_only:
        from datetime import date
        today = date.today().isoformat()
        return fetch_all(
            f"SELECT * FROM {p}_shows WHERE date >= ? OR date IS NULL ORDER BY date, time",
            (today,), db=db
        )
    return fetch_all(f"SELECT * FROM {p}_shows ORDER BY date DESC, time", db=db)


_DEFAULT_SHIFT_ROLES = ['Door', 'Bar', 'Bar', 'House Manager']


def create_show(tenant: dict, title: str, day: str = None, time: str = None,
                show_type_id: str = None, date: str = None, cost: str = None,
                capacity: int = 0, cast_ids: list = None) -> str:
    p, db = _p(tenant), _db(tenant)
    show_id = f"sh_{uuid.uuid4().hex[:8]}"
    execute(
        f"INSERT INTO {p}_shows (id, title, day, time, show_type_id, date, cost, capacity) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (show_id, title, day, time, show_type_id, date, cost, capacity or 0), db=db
    )
    if _table_exists(db, f'{p}_volunteer_shifts'):
        for role in _DEFAULT_SHIFT_ROLES:
            shift_id = f"vs_{uuid.uuid4().hex[:8]}"
            execute(
                f"INSERT INTO {p}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                (shift_id, show_id, role), db=db
            )
    if cast_ids and _table_exists(db, f'{p}_show_cast'):
        for performer_id in cast_ids:
            execute(
                f"INSERT OR IGNORE INTO {p}_show_cast (show_id, performer_id) VALUES (?, ?)",
                (show_id, performer_id), db=db
            )
    return show_id


def update_show(tenant: dict, show_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {'title', 'day', 'time', 'show_type_id', 'date', 'cost',
               'capacity', 'tickets_sold', 'revenue_override'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_shows SET {set_clause} WHERE id = ?",
        (*fields.values(), show_id), db=db
    )


def delete_show(tenant: dict, show_id: str) -> None:
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts WHERE show_id = ?", (show_id,), db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast WHERE show_id = ?", (show_id,), db=db)
    execute(f"DELETE FROM {p}_shows WHERE id = ?", (show_id,), db=db)


def delete_all_shows(tenant: dict) -> int:
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts", db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast", db=db)
    row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_shows", db=db)
    count = row['cnt'] if row else 0
    execute(f"DELETE FROM {p}_shows", db=db)
    return count


# ---------------------------------------------------------------------------
# Volunteer Shifts (request/accept flow)
# ---------------------------------------------------------------------------

def _ensure_shift_status_col(tenant: dict) -> None:
    """Idempotently add status column to volunteer_shifts table if missing."""
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({p}_volunteer_shifts)")}
    if 'status' not in cols:
        try:
            db.execute(f"ALTER TABLE {p}_volunteer_shifts ADD COLUMN status TEXT NOT NULL DEFAULT 'accepted'")
            db.commit()
        except Exception:
            pass


def _ensure_bar_slots(tenant: dict) -> None:
    """Idempotently backfill a second Bar slot for every existing show.

    Any show that has exactly one Bar row in ``{p}_volunteer_shifts`` receives a
    second one so the roster matches ``_DEFAULT_SHIFT_ROLES`` (Door × 1,
    Bar × 2, House Manager × 1).  Shows with zero or already two+ Bar slots are
    left untouched.

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts') or not _table_exists(db, f'{p}_shows'):
        return
    # Count Bar slots per show; insert the missing slot where count == 1.
    rows = fetch_all(
        f"SELECT show_id, COUNT(*) AS bar_count "
        f"FROM {p}_volunteer_shifts WHERE role = 'Bar' GROUP BY show_id",
        db=db
    )
    for row in rows:
        if row['bar_count'] < 2:
            for _ in range(2 - row['bar_count']):
                shift_id = f"vs_{uuid.uuid4().hex[:8]}"
                execute(
                    f"INSERT INTO {p}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                    (shift_id, row['show_id'], 'Bar'), db=db
                )


def get_shifts(tenant: dict) -> list[dict]:
    """Return all volunteer shift rows, enriched with the assigned student's name.

    Joins ``{p}_clients`` so that ``student_name`` is always populated when a
    student is assigned, regardless of whether that client is filtered from the
    runtime ``users`` context list (e.g. soft-deleted or owner-ghost rows).

    Args:
        tenant: Vessel tenant dict.

    Returns:
        List of shift dicts, each including a ``student_name`` key (str or None).
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return []
    _ensure_shift_status_col(tenant)
    _ensure_bar_slots(tenant)  # backfill second Bar slot for pre-existing shows
    sql = (
        f"SELECT vs.*, c.full_name AS student_name "
        f"FROM {p}_volunteer_shifts vs "
        f"LEFT JOIN {p}_clients c ON c.id = vs.student_id "
        f"ORDER BY vs.show_id, vs.id"
    )
    return fetch_all(sql, db=db)


def assign_shift(tenant: dict, shift_id: str, student_id: str | None) -> bool:
    """Assign a student to a shift (stage manager action). Sets status='requested'.

    Args:
        tenant: Vessel tenant dict.
        shift_id: Shift UUID to assign.
        student_id: Student UUID to assign, or None to clear.

    Returns:
        True if the shift was found and updated.
    """
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return False
    shift = fetch_one(f"SELECT * FROM {p}_volunteer_shifts WHERE id = ?", (shift_id,), db=db)
    if not shift:
        return False
    if student_id:
        # Stage manager assigning: set status to 'requested'
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = ?, status = 'requested' WHERE id = ?",
            (student_id, shift_id), db=db
        )
    else:
        # Clearing: remove student, reset status
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = NULL, status = 'accepted' WHERE id = ?",
            (shift_id,), db=db
        )
    return True


def respond_shift(tenant: dict, shift_id: str, student_id: str, status: str) -> bool:
    """Student accepts or declines a requested shift assignment.

    Args:
        tenant: Vessel tenant dict.
        shift_id: Shift UUID.
        student_id: Student UUID (must match the shift's assigned student_id).
        status: 'accepted' or 'declined'.

    Returns:
        True if the shift was found, matches the student, and was updated.
    """
    if status not in ('accepted', 'declined'):
        return False
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return False
    shift = fetch_one(
        f"SELECT * FROM {p}_volunteer_shifts WHERE id = ? AND student_id = ? AND status = 'requested'",
        (shift_id, student_id), db=db
    )
    if not shift:
        return False
    execute(
        f"UPDATE {p}_volunteer_shifts SET status = ? WHERE id = ?",
        (status, shift_id), db=db
    )
    # If declined, clear the student so the slot is free again
    if status == 'declined':
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = NULL WHERE id = ?",
            (shift_id,), db=db
        )
    return True


def get_student_shifts(tenant: dict, student_id: str) -> list[dict]:
    """Return shifts where a student is assigned (requested or accepted)."""
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return []
    return fetch_all(
        f"SELECT vs.*, s.title AS show_title, s.day, s.time, s.date "
        f"FROM {p}_volunteer_shifts vs "
        f"JOIN {p}_shows s ON s.id = vs.show_id "
        f"WHERE vs.student_id = ? ORDER BY s.date, s.time",
        (student_id,), db=db
    )


# ---------------------------------------------------------------------------
# Clients — extended bigyes fields
# ---------------------------------------------------------------------------

def get_clients_as_users(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return by_clients rows shaped like the bigyes 'users' list admin.html expects."""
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
            'id':                       row['id'],
            'name':                     full_name,
            'full_name':                full_name,
            'email':                    row.get('email') or '',
            'identity':                 identity,
            'role_type':                role_type,
            'level':                    level,
            'team':                     team,
            'status':                   'Active' if row.get('is_active', 1) else 'Inactive',
            'is_active':                bool(row.get('is_active', 1)),
            'is_volunteer':             bool(row.get('is_volunteer', 0)),
            'points':                   row.get('points') or 0,
            'yes_and_points':           row.get('points') or 0,
            'bio':                      row.get('bio') or '',
            'can_view_finances':        bool(row.get('can_view_finances', 0)),
            'must_change_password':     bool(row.get('must_change_password', 0)),
            'password_change_requested': bool(row.get('password_change_requested', 0)),
            'initials':                 initials,
            'tint':                     palette[i % len(palette)],
            'enrolled_classes':         enrollments_by_client.get(row['id'], []),
            'lastShow':                 '—',
            'avatar':                   '',
            'joined_at':                row.get('created_at') or '',
        })
    return users


def update_client_extended(tenant: dict, client_id: str, **fields) -> None:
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


# ---------------------------------------------------------------------------
# Member Payments (gym archetype)
# ---------------------------------------------------------------------------

def _payment_table_exists(tenant: dict) -> bool:
    return _table_exists(_db(tenant), f'{_p(tenant)}_member_payments')


def get_member_payments(tenant: dict, month: int = None, year: int = None,
                        date_from: str = None, date_to: str = None,
                        client_id: str = None, status: str = None) -> list[dict]:
    """Return payment records with optional date and member filters."""
    p, db = _p(tenant), _db(tenant)
    if not _payment_table_exists(tenant):
        return []

    sql = (
        f"SELECT mp.*, c.full_name AS member_name, c.email AS member_email "
        f"FROM {p}_member_payments mp "
        f"LEFT JOIN {p}_clients c ON c.id = mp.client_id WHERE 1=1"
    )
    params: list = []

    if month and year:
        sql += " AND mp.period_month = ? AND mp.period_year = ?"
        params += [month, year]
    elif month:
        sql += " AND mp.period_month = ?"
        params.append(month)
    elif year:
        sql += " AND mp.period_year = ?"
        params.append(year)

    if date_from:
        sql += " AND mp.payment_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND mp.payment_date <= ?"
        params.append(date_to)
    if client_id:
        sql += " AND mp.client_id = ?"
        params.append(client_id)
    if status:
        sql += " AND mp.status = ?"
        params.append(status)

    sql += " ORDER BY mp.payment_date DESC"
    return fetch_all(sql, tuple(params), db=db)


def create_member_payment(tenant: dict, client_id: str, amount: float,
                          sessions_purchased: int = 0, payment_method: str = 'cash',
                          notes: str = None, period_month: int = None,
                          period_year: int = None, status: str = 'paid') -> str:
    """Record a payment and sync the member's session count and payment_status."""
    import uuid as _uuid
    from datetime import date as _date
    p, db = _p(tenant), _db(tenant)

    if not _payment_table_exists(tenant):
        return ''

    payment_id = str(_uuid.uuid4())
    today = _date.today().isoformat()
    pm = period_month or _date.today().month
    py = period_year or _date.today().year

    execute(
        f"INSERT INTO {p}_member_payments "
        f"(id, client_id, amount, sessions_purchased, payment_date, payment_method, notes, status, period_month, period_year) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (payment_id, client_id, amount, sessions_purchased, today, payment_method, notes, status, pm, py),
        db=db
    )

    if sessions_purchased > 0:
        execute(
            f"UPDATE {p}_clients SET sessions_purchased = COALESCE(sessions_purchased,0) + ?, "
            f"payment_status = 'paid' WHERE id = ?",
            (sessions_purchased, client_id), db=db
        )
    return payment_id


def mark_payment_status(tenant: dict, payment_id: str, status: str) -> bool:
    """Flip the status of a single payment record."""
    p, db = _p(tenant), _db(tenant)
    if status not in ('paid', 'pending', 'overdue') or not _payment_table_exists(tenant):
        return False
    execute(
        f"UPDATE {p}_member_payments SET status = ? WHERE id = ?",
        (status, payment_id), db=db
    )
    return True


def mark_member_payment_status(tenant: dict, client_id: str, payment_status: str) -> None:
    """Update the payment_status flag on a member client record."""
    p, db = _p(tenant), _db(tenant)
    if payment_status not in ('paid', 'pending', 'overdue'):
        return
    execute(
        f"UPDATE {p}_clients SET payment_status = ? WHERE id = ?",
        (payment_status, client_id), db=db
    )


def get_payment_summary_kpi(tenant: dict, month: int = None, year: int = None) -> dict:
    """Return KPI dict: paid/overdue/pending member counts and collected amounts."""
    p, db = _p(tenant), _db(tenant)

    members = fetch_all(
        f"SELECT id, full_name, email, payment_status, next_payment_due, monthly_fee, "
        f"sessions_purchased, points, is_active FROM {p}_clients "
        f"WHERE identity = 'student' AND is_active = 1",
        db=db
    )
    total_members = len(members)
    paid_count = sum(1 for m in members if m['payment_status'] == 'paid')
    overdue_count = sum(1 for m in members if m['payment_status'] == 'overdue')
    pending_count = sum(1 for m in members if m['payment_status'] in ('pending', None, ''))

    if not _payment_table_exists(tenant):
        return {
            'total_members': total_members, 'paid': paid_count,
            'overdue': overdue_count, 'pending': pending_count,
            'amount_collected': 0.0, 'amount_outstanding': 0.0,
        }

    sql = f"SELECT COALESCE(SUM(amount),0) AS v FROM {p}_member_payments WHERE status = 'paid'"
    params: list = []
    if month and year:
        sql += " AND period_month = ? AND period_year = ?"
        params += [month, year]
    row = fetch_one(sql, tuple(params), db=db)
    amount_collected = row['v'] if row else 0.0
    outstanding = sum((m['monthly_fee'] or 0) for m in members if m['payment_status'] in ('overdue', 'pending'))

    return {
        'total_members': total_members,
        'paid': paid_count,
        'overdue': overdue_count,
        'pending': pending_count,
        'amount_collected': amount_collected,
        'amount_outstanding': outstanding,
    }


def get_clients_with_payment_info(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return members enriched with trainer name, last payment date and sessions remaining."""
    p, db = _p(tenant), _db(tenant)
    sql = (
        f"SELECT c.*, t.full_name AS trainer_name "
        f"FROM {p}_clients c "
        f"LEFT JOIN {p}_clients t ON t.id = c.trainer_id "
        f"WHERE c.identity = 'student'"
    )
    if not include_inactive:
        sql += " AND c.is_active = 1"
    sql += " ORDER BY c.full_name"
    members = fetch_all(sql, db=db)

    latest_map: dict[str, str] = {}
    if _payment_table_exists(tenant):
        rows = fetch_all(
            f"SELECT client_id, MAX(payment_date) AS last_paid "
            f"FROM {p}_member_payments WHERE status='paid' GROUP BY client_id",
            db=db
        )
        latest_map = {r['client_id']: r['last_paid'] for r in rows}

    att_map: dict[str, int] = {}
    for row in fetch_all(f"SELECT client_id, COUNT(*) AS cnt FROM {p}_attendance GROUP BY client_id", db=db):
        att_map[row['client_id']] = row['cnt']

    result = []
    for m in members:
        mid = m['id']
        sessions_purchased = m.get('sessions_purchased') or 0
        sessions_used = att_map.get(mid, m.get('points') or 0)
        sessions_remaining = max(0, sessions_purchased - sessions_used)
        result.append({
            **dict(m),
            'trainer_name': m.get('trainer_name') or '—',
            'last_payment_date': latest_map.get(mid) or '—',
            'sessions_used': sessions_used,
            'sessions_remaining': sessions_remaining,
        })
    return result


# ---------------------------------------------------------------------------
# Weekly Calendar (gym — dashboard)
# ---------------------------------------------------------------------------

def get_weekly_calendar(tenant: dict) -> list[dict]:
    """
    Return 7-element list of day dicts for the dashboard calendar.
    Each dict: short, full, iso, date_label, is_today, classes.
    """
    from datetime import date as _date, timedelta as _td
    today = _date.today()
    monday = today - _td(days=today.weekday())

    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    short_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    all_classes = get_classes(tenant)
    class_by_day: dict[str, list] = {d: [] for d in day_names}
    for c in all_classes:
        day = c.get('schedule_day') or ''
        if day in class_by_day:
            class_by_day[day].append(c)

    week_days = []
    for i, (full, short) in enumerate(zip(day_names, short_names)):
        iso = (monday + _td(days=i)).isoformat()
        week_days.append({
            'full': full,
            'short': short,
            'iso': iso,
            'date_label': (monday + _td(days=i)).strftime('%-d %b'),
            'is_today': iso == today.isoformat(),
            'classes': class_by_day[full],
        })
    return week_days


# ---------------------------------------------------------------------------
# Enhanced attendance helpers
# ---------------------------------------------------------------------------

def get_attendance_for_class(tenant: dict, class_id: str, limit: int = 50) -> list[dict]:
    """Return attendance records for a specific class."""
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"SELECT a.*, c.full_name AS member_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
            f"WHERE a.class_id = ? ORDER BY a.checked_in_at DESC LIMIT ?",
            (class_id, limit), db=db
        )
    except Exception:
        return []


def get_attendance_stats(tenant: dict) -> dict:
    """Return check-in counts: today, this week, this month, all time."""
    from datetime import date as _date, timedelta as _td
    p, db = _p(tenant), _db(tenant)
    today = _date.today()
    week_start = (today - _td(days=today.weekday())).isoformat()
    month_start = today.replace(day=1).isoformat()
    today_str = today.isoformat()

    def _count(where: str, params: tuple = ()) -> int:
        row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_attendance WHERE {where}", params, db=db)
        return row['cnt'] if row else 0

    return {
        'today': _count("DATE(checked_in_at) = ?", (today_str,)),
        'this_week': _count("DATE(checked_in_at) >= ?", (week_start,)),
        'this_month': _count("DATE(checked_in_at) >= ?", (month_start,)),
        'total': _count("1=1"),
    }


def get_enrolled_members_for_class(tenant: dict, class_id: str) -> list[dict]:
    """Return active members enrolled in a specific class."""
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"SELECT c.id, c.full_name, c.email, c.is_active "
            f"FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1 ORDER BY c.full_name",
            (class_id,), db=db
        )
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Inbox / Messaging
# ---------------------------------------------------------------------------

def _ensure_inbox_schema(tenant: dict) -> None:
    """Create the by_inbox table if it doesn't exist yet."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox (
            id           TEXT PRIMARY KEY,
            sender_email TEXT NOT NULL,
            sender_name  TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            subject      TEXT NOT NULL,
            body         TEXT NOT NULL DEFAULT '',
            is_read      INTEGER NOT NULL DEFAULT 0,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Replies table (threaded messages)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox_replies (
            id           TEXT PRIMARY KEY,
            message_id   TEXT NOT NULL REFERENCES {p}_inbox(id),
            sender_email TEXT NOT NULL,
            sender_name  TEXT NOT NULL,
            body         TEXT NOT NULL,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


def send_inbox_message(tenant: dict, sender_email: str, sender_name: str,
                       recipient_email: str, subject: str, body: str) -> str:
    # pylint: disable=too-many-arguments
    """Insert a message into the recipient's inbox. Returns the new message id."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    msg_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox (id, sender_email, sender_name, recipient_email, subject, body) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (msg_id, sender_email, sender_name, recipient_email, subject, body), db=db
    )
    return msg_id


def get_inbox_messages(tenant: dict, recipient_email: str) -> list[dict]:
    """Return all inbox messages for a user (received + sent), newest first, with replies.

    Received rows have ``recipient_email = current_user``; sent rows have
    ``sender_email = current_user AND recipient_email != current_user``.  Both
    are merged and sorted by ``created_at`` DESC so the user sees a unified view.
    A ``_is_sent`` bool flag is added to each row so the UI can label sent items.

    Args:
        tenant:          Vessel tenant dict.
        recipient_email: Email of the inbox owner.

    Returns:
        List of message dicts, each with a ``replies`` list and ``_is_sent`` bool.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Received messages
    received = fetch_all(
        f"SELECT * FROM {p}_inbox WHERE recipient_email = ? ORDER BY created_at DESC",
        (recipient_email,), db=db
    )
    # Sent messages (exclude self-to-self)
    sent = fetch_all(
        f"SELECT * FROM {p}_inbox "
        f"WHERE sender_email = ? AND recipient_email != ? "
        f"ORDER BY created_at DESC",
        (recipient_email, recipient_email), db=db
    )

    # Merge, de-duplicate by id (a message could theoretically match both),
    # then sort newest first
    seen: set = set()
    merged = []
    for m in received:
        if m['id'] not in seen:
            seen.add(m['id'])
            d = dict(m)
            d['_is_sent'] = False
            merged.append(d)
    for m in sent:
        if m['id'] not in seen:
            seen.add(m['id'])
            d = dict(m)
            d['_is_sent'] = True
            merged.append(d)
    merged.sort(key=lambda x: x.get('created_at') or '', reverse=True)

    # Attach replies to each thread
    result = []
    for d in merged:
        replies = fetch_all(
            f"SELECT * FROM {p}_inbox_replies WHERE message_id = ? ORDER BY created_at",
            (d['id'],), db=db
        )
        d['replies'] = [dict(r) for r in replies]
        result.append(d)
    return result


def get_inbox_unread_count(tenant: dict, recipient_email: str) -> int:
    """Return the number of unread messages for a recipient."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_inbox WHERE recipient_email = ? AND is_read = 0",
        (recipient_email,), db=db
    )
    return row['cnt'] if row else 0


def mark_inbox_message_read(tenant: dict, message_id: str) -> None:
    """Mark a single message as read."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_inbox SET is_read = 1 WHERE id = ?",
        (message_id,), db=db
    )


def add_inbox_reply(tenant: dict, message_id: str,
                    sender_email: str, sender_name: str, body: str) -> str:
    """Append a reply to an inbox thread. Returns the new reply id."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    reply_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox_replies (id, message_id, sender_email, sender_name, body) "
        f"VALUES (?, ?, ?, ?, ?)",
        (reply_id, message_id, sender_email, sender_name, body), db=db
    )
    return reply_id


# ---------------------------------------------------------------------------
# Recurring expense management (gym archetype)
# ---------------------------------------------------------------------------

def get_expenses(tenant: dict, include_one_time: bool = True,
                 recurring_only: bool = False) -> list[dict]:
    """Return expense ledger rows, optionally filtered to recurring-only."""
    p, db = _p(tenant), _db(tenant)
    tbl = _ledger_table(tenant)
    sql = f"SELECT * FROM {tbl} WHERE entry_type = 'expense'"
    if recurring_only:
        sql += " AND is_recurring = 1"
    elif not include_one_time:
        sql += " AND is_recurring = 0"
    sql += " ORDER BY recorded_at DESC"
    return fetch_all(sql, db=db)


def create_expense(tenant: dict, category: str, amount: float,
                   description: str = None, is_recurring: bool = False,
                   recurring_interval: str = None, next_recurrence: str = None,
                   expense_category: str = None) -> str:
    """Insert an expense row with optional recurring metadata."""
    import uuid as _uuid
    p, db = _p(tenant), _db(tenant)
    tbl = _ledger_table(tenant)
    eid = str(_uuid.uuid4())
    execute(
        f"INSERT INTO {tbl} "
        f"(id, entry_type, category, amount, description, "
        f"is_recurring, recurring_interval, next_recurrence, expense_category) "
        f"VALUES (?, 'expense', ?, ?, ?, ?, ?, ?, ?)",
        (eid, category, amount, description,
         1 if is_recurring else 0,
         recurring_interval, next_recurrence, expense_category),
        db=db
    )
    return eid


def get_recurring_expenses_summary(tenant: dict) -> list[dict]:
    """Return all active recurring expenses with computed annual cost."""
    p, db = _p(tenant), _db(tenant)
    tbl = _ledger_table(tenant)
    rows = fetch_all(
        f"SELECT description, amount, recurring_interval, next_recurrence, expense_category, "
        f"MAX(recorded_at) as last_recorded "
        f"FROM {tbl} WHERE entry_type='expense' AND is_recurring=1 "
        f"GROUP BY description, recurring_interval ORDER BY amount DESC",
        db=db
    )
    multipliers = {'weekly': 52, 'monthly': 12, 'quarterly': 4, 'yearly': 1}
    result = []
    for r in rows:
        m = multipliers.get(r['recurring_interval'] or 'monthly', 12)
        result.append({**dict(r), 'annual_cost': round(r['amount'] * m, 2)})
    return result


# ---------------------------------------------------------------------------
# Comprehensive reporting KPIs (gym archetype)
# ---------------------------------------------------------------------------

def get_reporting_kpi(tenant: dict) -> dict:
    """
    Build the full reporting KPI dict for the gym reporting dashboard.

    Returns a single dict with three sub-sections:
      business   — revenue, expenses, margins, recurring cost breakdown
      retention  — member counts, churn, at-risk, tenure, LTV
      expansion  — class fill rates, trainer load, growth signals
    """
    from datetime import date as _date, timedelta as _td
    p, db = _p(tenant), _db(tenant)
    tbl = _ledger_table(tenant)
    today = _date.today()

    # ── helpers ──────────────────────────────────────────────────────
    def _sum(where: str, params: tuple = ()) -> float:
        r = fetch_one(f"SELECT COALESCE(SUM(amount),0) AS v FROM {tbl} WHERE {where}",
                      params, db=db)
        return round(r['v'] if r else 0.0, 2)

    def _cnt(table_sfx: str, where: str = '1=1', params: tuple = ()) -> int:
        r = fetch_one(f"SELECT COUNT(*) AS c FROM {p}_{table_sfx} WHERE {where}",
                      params, db=db)
        return r['c'] if r else 0

    month_start = today.replace(day=1).isoformat()
    prev_month_end = (today.replace(day=1) - _td(days=1))
    prev_month_start = prev_month_end.replace(day=1).isoformat()
    year_start = today.replace(month=1, day=1).isoformat()
    d30 = (today - _td(days=30)).isoformat()

    # ── BUSINESS KPIs ────────────────────────────────────────────────
    rev_month  = _sum("entry_type='revenue' AND DATE(recorded_at) >= ?", (month_start,))
    rev_prev   = _sum("entry_type='revenue' AND DATE(recorded_at) BETWEEN ? AND ?",
                      (prev_month_start, prev_month_end.isoformat()))
    rev_ytd    = _sum("entry_type='revenue' AND DATE(recorded_at) >= ?", (year_start,))
    exp_month  = _sum("entry_type='expense' AND DATE(recorded_at) >= ?", (month_start,))
    exp_prev   = _sum("entry_type='expense' AND DATE(recorded_at) BETWEEN ? AND ?",
                      (prev_month_start, prev_month_end.isoformat()))
    exp_ytd    = _sum("entry_type='expense' AND DATE(recorded_at) >= ?", (year_start,))
    net_month  = round(rev_month - exp_month, 2)
    net_ytd    = round(rev_ytd - exp_ytd, 2)
    margin_pct = round((net_month / rev_month * 100) if rev_month else 0, 1)
    mom_growth = round(((rev_month - rev_prev) / rev_prev * 100) if rev_prev else 0, 1)
    mrr        = _sum("entry_type='revenue' AND category='subscription' AND DATE(recorded_at) >= ?",
                      (month_start,))

    # Recurring costs total (monthly equivalent)
    rec_rows = fetch_all(
        f"SELECT recurring_interval, amount, expense_category, description "
        f"FROM {tbl} WHERE entry_type='expense' AND is_recurring=1 "
        f"GROUP BY description, recurring_interval",
        db=db
    )
    _mul = {'weekly': 4.33, 'monthly': 1, 'quarterly': 0.333, 'yearly': 0.0833}
    recurring_monthly_total = round(
        sum(r['amount'] * _mul.get(r['recurring_interval'] or 'monthly', 1)
            for r in rec_rows), 2
    )
    by_exp_category: dict[str, float] = {}
    for r in rec_rows:
        cat = r['expense_category'] or 'other'
        by_exp_category[cat] = round(
            by_exp_category.get(cat, 0) + r['amount'] * _mul.get(r['recurring_interval'] or 'monthly', 1), 2
        )

    # 6-month revenue & expense trend
    trend = []
    for i in range(5, -1, -1):
        m_date = today.replace(day=1)
        for _ in range(i):
            m_date = (m_date - _td(days=1)).replace(day=1)
        m_start = m_date.isoformat()
        m_end_dt = (m_date.replace(day=28) + _td(days=4)).replace(day=1) - _td(days=1)
        m_end = m_end_dt.isoformat()
        r_rev  = _sum("entry_type='revenue' AND DATE(recorded_at) BETWEEN ? AND ?", (m_start, m_end))
        r_exp  = _sum("entry_type='expense' AND DATE(recorded_at) BETWEEN ? AND ?", (m_start, m_end))
        trend.append({
            'month': m_date.strftime('%b %Y'),
            'month_short': m_date.strftime('%b'),
            'revenue': r_rev,
            'expenses': r_exp,
            'net': round(r_rev - r_exp, 2),
        })

    # ── RETENTION KPIs ───────────────────────────────────────────────
    active_members = _cnt('clients', "identity='student' AND is_active=1")
    inactive_members = _cnt('clients', "identity='student' AND is_active=0")
    new_month = _cnt('clients', "identity='student' AND DATE(created_at) >= ?", (month_start,))
    new_prev  = _cnt('clients', "identity='student' AND DATE(created_at) BETWEEN ? AND ?",
                     (prev_month_start, prev_month_end.isoformat()))

    # At-risk: active members with no attendance in 30 days
    at_risk_rows = fetch_all(
        f"SELECT c.id, c.full_name, c.email, c.next_payment_due, c.payment_status, "
        f"MAX(a.checked_in_at) as last_seen "
        f"FROM {p}_clients c "
        f"LEFT JOIN {p}_attendance a ON a.client_id = c.id "
        f"WHERE c.identity='student' AND c.is_active=1 "
        f"GROUP BY c.id "
        f"HAVING last_seen IS NULL OR DATE(last_seen) < ?",
        (d30,), db=db
    )
    at_risk_count = len(at_risk_rows)

    # Average tenure days
    tenure_row = fetch_one(
        f"SELECT AVG(julianday('now') - julianday(created_at)) AS avg_t "
        f"FROM {p}_clients WHERE identity='student' AND is_active=1",
        db=db
    )
    avg_tenure_days = round(tenure_row['avg_t'] if tenure_row and tenure_row['avg_t'] else 0, 0)

    # Churn: members deactivated in last 30/60/90 days
    # (approximated as is_active=0; we don't track deactivation date, so use attendance gap)
    churned_30 = at_risk_count  # conservative: at-risk ≈ potential churn
    churn_rate_30 = round((churned_30 / active_members * 100) if active_members else 0, 1)
    retention_rate = round(100 - churn_rate_30, 1)

    # Avg sessions per member (last 30 days)
    att_30_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_attendance WHERE DATE(checked_in_at) >= ?",
        (d30,), db=db
    )
    att_30 = att_30_row['cnt'] if att_30_row else 0
    avg_sessions_30d = round(att_30 / active_members, 1) if active_members else 0

    # LTV: average total payment collected per member
    ltv_row = fetch_one(
        f"SELECT COALESCE(AVG(member_total),0) AS ltv FROM ("
        f"  SELECT client_id, SUM(amount) AS member_total "
        f"  FROM {p}_member_payments WHERE status='paid' GROUP BY client_id"
        f")",
        db=db
    ) if _table_exists(db, f'{p}_member_payments') else None
    avg_ltv = round(ltv_row['ltv'] if ltv_row else 0, 2)

    # Revenue per active member
    rev_per_member = round(rev_month / active_members, 2) if active_members else 0

    # ── EXPANSION KPIs ───────────────────────────────────────────────
    classes = fetch_all(
        f"SELECT c.id, c.name, c.capacity, c.instructor, c.schedule_day, "
        f"(SELECT COUNT(*) FROM {p}_enrollments e WHERE e.class_id=c.id) AS enrolled "
        f"FROM {p}_classes c WHERE c.is_active=1",
        db=db
    )
    total_capacity  = sum(c['capacity'] or 0 for c in classes)
    total_enrolled  = sum(c['enrolled'] for c in classes)
    avg_fill_rate   = round((total_enrolled / total_capacity * 100) if total_capacity else 0, 1)
    classes_near_capacity = [c for c in classes if c['capacity'] and c['enrolled'] >= c['capacity'] * 0.8]
    classes_underutilized = [c for c in classes if c['capacity'] and c['enrolled'] < c['capacity'] * 0.4]

    # Busiest day of week
    day_att = fetch_all(
        f"SELECT strftime('%w', checked_in_at) AS dow, COUNT(*) AS cnt "
        f"FROM {p}_attendance WHERE DATE(checked_in_at) >= ? "
        f"GROUP BY dow ORDER BY cnt DESC LIMIT 1",
        (d90,), db=db
    )
    day_names_map = {'0':'Sunday','1':'Monday','2':'Tuesday','3':'Wednesday',
                     '4':'Thursday','5':'Friday','6':'Saturday'}
    busiest_day = day_names_map.get(day_att[0]['dow'], '—') if day_att else '—'

    # Trainer load: members assigned per trainer
    trainer_load = fetch_all(
        f"SELECT t.full_name AS trainer, COUNT(m.id) AS members "
        f"FROM {p}_clients t "
        f"LEFT JOIN {p}_clients m ON m.trainer_id=t.id AND m.identity='student' AND m.is_active=1 "
        f"WHERE t.identity='trainer' AND t.is_active=1 "
        f"GROUP BY t.id ORDER BY members DESC",
        db=db
    )
    avg_members_per_trainer = round(
        sum(r['members'] for r in trainer_load) / len(trainer_load)
        if trainer_load else 0, 1
    )

    # Growth signals
    member_growth_mom = round(
        ((new_month - new_prev) / new_prev * 100) if new_prev else 0, 1
    )

    return {
        # ── Business ─────────────────────────────────────────────
        'business': {
            'mrr':                    mrr,
            'rev_month':              rev_month,
            'rev_prev':               rev_prev,
            'rev_ytd':                rev_ytd,
            'exp_month':              exp_month,
            'exp_prev':               exp_prev,
            'exp_ytd':                exp_ytd,
            'net_month':              net_month,
            'net_ytd':                net_ytd,
            'margin_pct':             margin_pct,
            'mom_growth':             mom_growth,
            'recurring_monthly_total': recurring_monthly_total,
            'by_expense_category':    by_exp_category,
            'trend':                  trend,
            'recurring_expenses':     rec_rows,
        },
        # ── Retention ────────────────────────────────────────────
        'retention': {
            'active_members':      active_members,
            'inactive_members':    inactive_members,
            'new_month':           new_month,
            'new_prev_month':      new_prev,
            'at_risk':             at_risk_rows[:8],
            'at_risk_count':       at_risk_count,
            'churn_rate_30':       churn_rate_30,
            'retention_rate':      retention_rate,
            'avg_tenure_days':     int(avg_tenure_days),
            'avg_sessions_30d':    avg_sessions_30d,
            'avg_ltv':             avg_ltv,
            'rev_per_member':      rev_per_member,
            'member_growth_mom':   member_growth_mom,
        },
        # ── Expansion ────────────────────────────────────────────
        'expansion': {
            'total_capacity':         total_capacity,
            'total_enrolled':         total_enrolled,
            'avg_fill_rate':          avg_fill_rate,
            'classes':                [dict(c) for c in classes],
            'classes_near_capacity':  [dict(c) for c in classes_near_capacity],
            'classes_underutilized':  [dict(c) for c in classes_underutilized],
            'busiest_day':            busiest_day,
            'trainer_load':           [dict(r) for r in trainer_load],
            'avg_members_per_trainer': avg_members_per_trainer,
        },
    }


# ---------------------------------------------------------------------------
# Challenge System (BigYes — improvisation challenges)
# ---------------------------------------------------------------------------

def _ensure_challenge_schema(tenant: dict) -> None:
    """Create the challenge system tables if they don't exist yet."""
    p, db = _p(tenant), _db(tenant)
    # Challenges posted by teachers/stage managers
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenges (
            id             TEXT PRIMARY KEY,
            title          TEXT NOT NULL,
            description    TEXT NOT NULL DEFAULT '',
            posted_by      TEXT NOT NULL,          -- email of teacher/SM
            posted_by_name TEXT NOT NULL,
            class_id       TEXT NOT NULL DEFAULT '', -- class this challenge belongs to
            points         INTEGER NOT NULL DEFAULT 20,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at     TIMESTAMP NOT NULL,      -- 48h after creation
            is_resolved    INTEGER NOT NULL DEFAULT 0,
            is_active      INTEGER NOT NULL DEFAULT 1, -- 1 while open
            winner_email   TEXT,                    -- set when resolved
            winner_name    TEXT
        )
    """)
    # Migrations for columns added after initial creation — also rescue
    # schemas poisoned by the barebones CREATE TABLE in api_class_challenge_responses
    for col, col_type, default in [
        # Always-needed columns (may be missing from barebones table)
        ('title',          'TEXT',    "''"),
        ('description',    'TEXT',    "''"),
        ('posted_by',      'TEXT',    "''"),
        ('posted_by_name', 'TEXT',    "''"),
        ('class_id',       'TEXT',    "''"),
        ('points',         'INTEGER', '20'),
        # SQLite does not allow function expressions in ALTER TABLE ADD COLUMN
        # defaults (only NULL, literal constants, or CURRENT_TIMESTAMP).
        # post_challenge() always supplies an explicit expires_at value, so
        # NULL is safe here.
        ('created_at',     'TIMESTAMP', None),
        ('expires_at',     'TIMESTAMP', None),
        ('is_resolved',    'INTEGER', '0'),
        ('is_active',      'INTEGER', '1'),
        ('winner_email',   'TEXT',    None),
        ('winner_name',    'TEXT',    None),
    ]:
        try:
            if default is not None:
                db.execute(
                    f"ALTER TABLE {p}_challenges ADD COLUMN {col} {col_type} DEFAULT {default}"
                )
            else:
                db.execute(
                    f"ALTER TABLE {p}_challenges ADD COLUMN {col} {col_type}"
                )
        except Exception:
            pass  # column already exists
    # Challenge acceptances (which student accepted, and their 30s response window)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_acceptances (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            student_email TEXT NOT NULL,
            student_name  TEXT NOT NULL,
            accepted_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            response_due  TIMESTAMP NOT NULL,     -- accepted_at + 30s
            responded     INTEGER NOT NULL DEFAULT 0
        )
    """)
    # Submitted responses (video URL or text)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_responses (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            student_email TEXT NOT NULL,
            student_name  TEXT NOT NULL,
            response_text TEXT NOT NULL DEFAULT '',
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Migrate columns that may be missing from the barebones
    # {p}_challenge_responses table created by api_class_challenge_responses
    # (which used student_id / submitted_at instead of student_email / created_at)
    for col, col_type, default in [
        ('student_email', 'TEXT',   "''"),
        ('student_name',  'TEXT',   "''"),
        # SQLite does not allow function expressions in ALTER TABLE ADD
        # COLUMN defaults.  Use NULL here — the application always sets
        # created_at explicitly when inserting via submit_challenge_response().
        ('created_at',    'TIMESTAMP', None),
    ]:
        try:
            if default is not None:
                db.execute(
                    f"ALTER TABLE {p}_challenge_responses ADD COLUMN {col} {col_type} DEFAULT {default}"
                )
            else:
                db.execute(
                    f"ALTER TABLE {p}_challenge_responses ADD COLUMN {col} {col_type}"
                )
        except Exception:
            pass  # column already exists
    # Peer ratings (favorite / upvote)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_ratings (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            response_id   TEXT NOT NULL REFERENCES {p}_challenge_responses(id),
            rater_email   TEXT NOT NULL,
            is_favorite   INTEGER NOT NULL DEFAULT 0,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(challenge_id, rater_email)
        )
    """)
    db.commit()


def get_pending_challenges(tenant: dict, student_email: str = None,
                           class_id: str = '') -> list[dict]:
    """Return all unresolved, non-expired challenges for a class.

    Also performs lazy resolution: any challenge whose expires_at has passed
    but is still marked unresolved will be resolved (winner chosen) before the
    result list is built, so students always see an up-to-date state.

    Each challenge dict includes:
      - id, title, description, points, posted_by_name, created_at, expires_at
      - class_id: the class this challenge belongs to
      - accepted: bool — whether this student accepted
      - responded: bool — whether this student responded (if accepted)
      - total_responders: int — count of students who responded
      - user_rated: bool — whether this student has rated

    Args:
        tenant:       Vessel tenant dict.
        student_email: If provided, adds per-student acceptance/response flags.
        class_id:      If provided, limits results to this class.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')

    # ── Lazy resolution: close any expired-but-still-open challenges ─────
    expired = fetch_all(
        f"SELECT id FROM {p}_challenges WHERE is_resolved = 0 AND expires_at <= ?",
        (now,), db=db
    )
    for row in expired:
        # resolve_challenge_winner returns None if no responses; either way
        # mark it resolved so it stops appearing in the pending list.
        result = resolve_challenge_winner(tenant, row['id'])
        if result is None:
            # No responses — just mark it closed without a winner.
            execute(
                f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?",
                (row['id'],), db=db
            )

    # ── Fetch live challenges ─────────────────────────────────────────────
    if class_id:
        challenges = fetch_all(
            f"SELECT * FROM {p}_challenges "
            f"WHERE is_resolved = 0 AND expires_at > ? AND class_id = ? "
            f"ORDER BY created_at DESC",
            (now, class_id), db=db
        )
    else:
        challenges = fetch_all(
            f"SELECT * FROM {p}_challenges WHERE is_resolved = 0 AND expires_at > ? "
            f"ORDER BY created_at DESC",
            (now,), db=db
        )

    result = []
    for ch in challenges:
        d = dict(ch)

        # Count responders
        row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_responses WHERE challenge_id = ?",
            (ch['id'],), db=db
        )
        d['total_responders'] = row['cnt'] if row else 0

        if student_email:
            # Check if this student accepted
            acc = fetch_one(
                f"SELECT * FROM {p}_challenge_acceptances "
                f"WHERE challenge_id = ? AND student_email = ?",
                (ch['id'], student_email), db=db
            )
            d['accepted'] = acc is not None
            d['responded'] = bool(acc and acc['responded']) if acc else False
            # Check if this student rated
            rat = fetch_one(
                f"SELECT id FROM {p}_challenge_ratings "
                f"WHERE challenge_id = ? AND rater_email = ?",
                (ch['id'], student_email), db=db
            )
            d['user_rated'] = rat is not None
        else:
            d['accepted'] = False
            d['responded'] = False
            d['user_rated'] = False

        result.append(d)

    return result


def get_all_challenges(tenant: dict, limit: int = 50) -> list[dict]:
    """Return all challenges (resolved and unresolved), newest first."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_challenges ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db
    )


def post_challenge(tenant: dict, title: str, description: str,
                   posted_by: str, posted_by_name: str,
                   points: int = 20, expires_hours: int = 48,
                   class_id: str = '') -> str:
    """Post a new challenge scoped to a class. Returns the challenge id.

    Args:
        tenant:          Vessel tenant dict.
        title:           The challenge prompt text shown to students.
        description:     Extended description (defaults to title if omitted).
        posted_by:       Email of the posting teacher/SM.
        posted_by_name:  Display name of the poster.
        points:          Points awarded to the winner (default 20).
        expires_hours:   Hours until the challenge closes (default 48).
        class_id:        ID of the class this challenge is sent to.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(hours=expires_hours)).isoformat(timespec='seconds')
    now_ts = now.isoformat(timespec='seconds')
    execute(
        f"INSERT INTO {p}_challenges "
        f"(id, title, description, posted_by, posted_by_name, class_id, points, expires_at, created_at) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ch_id, title, description, posted_by, posted_by_name, class_id, points, expires, now_ts),
        db=db
    )
    return ch_id


def accept_challenge(tenant: dict, challenge_id: str, student_email: str,
                     student_name: str, duration_seconds: int = 30) -> bool:
    """Accept a challenge. Returns False if already accepted or challenge is resolved."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Check challenge exists and is not resolved
    ch = fetch_one(
        f"SELECT id, is_resolved FROM {p}_challenges WHERE id = ?",
        (challenge_id,), db=db
    )
    if not ch or ch['is_resolved']:
        return False

    # Check not already accepted
    existing = fetch_one(
        f"SELECT id FROM {p}_challenge_acceptances "
        f"WHERE challenge_id = ? AND student_email = ?",
        (challenge_id, student_email), db=db
    )
    if existing:
        return False

    now = datetime.now(timezone.utc)
    response_due = (now + timedelta(seconds=duration_seconds)).isoformat(timespec='seconds')
    acc_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_challenge_acceptances "
        f"(id, challenge_id, student_email, student_name, response_due) "
        f"VALUES (?, ?, ?, ?, ?)",
        (acc_id, challenge_id, student_email, student_name, response_due),
        db=db
    )
    return True


def submit_challenge_response(tenant: dict, challenge_id: str,
                              student_email: str, student_name: str,
                              response_text: str) -> bool:
    """Submit a response for an accepted challenge within the 30s window.

    Returns False if the student hasn't accepted, the window expired,
    or they already responded.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Check acceptance exists and within window
    acc = fetch_one(
        f"SELECT * FROM {p}_challenge_acceptances "
        f"WHERE challenge_id = ? AND student_email = ?",
        (challenge_id, student_email), db=db
    )
    if not acc:
        return False
    if acc['responded']:
        return False

    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if now > acc['response_due']:
        return False  # window expired

    # Insert response
    resp_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_challenge_responses "
        f"(id, challenge_id, student_email, student_name, response_text) "
        f"VALUES (?, ?, ?, ?, ?)",
        (resp_id, challenge_id, student_email, student_name, response_text),
        db=db
    )

    # Mark acceptance as responded
    execute(
        f"UPDATE {p}_challenge_acceptances SET responded = 1 "
        f"WHERE id = ?",
        (acc['id'],), db=db
    )
    return True


def get_challenge_responses(tenant: dict, challenge_id: str) -> list[dict]:
    """Return all responses for a challenge, with rating info."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    responses = fetch_all(
        f"SELECT * FROM {p}_challenge_responses WHERE challenge_id = ? ORDER BY created_at",
        (challenge_id,), db=db
    )
    result = []
    for r in responses:
        d = dict(r)
        # Count favorites
        fav_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings "
            f"WHERE response_id = ? AND is_favorite = 1",
            (r['id'],), db=db
        )
        d['favorite_count'] = fav_row['cnt'] if fav_row else 0
        # Total ratings count
        rat_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings "
            f"WHERE response_id = ?",
            (r['id'],), db=db
        )
        d['rating_count'] = rat_row['cnt'] if rat_row else 0
        result.append(d)
    return result


def rate_challenge_response(tenant: dict, challenge_id: str,
                            rater_email: str, response_id: str,
                            is_favorite: bool = True) -> bool:
    # pylint: disable=broad-exception-caught
    """Rate (favorite) a challenge response. One rating per person per challenge."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    try:
        rat_id = str(uuid.uuid4())
        execute(
            f"INSERT OR REPLACE INTO {p}_challenge_ratings "
            f"(id, challenge_id, response_id, rater_email, is_favorite) "
            f"VALUES (?, ?, ?, ?, ?)",
            (rat_id, challenge_id, response_id, rater_email, 1 if is_favorite else 0),
            db=db
        )
        return True
    except Exception:
        return False


def resolve_challenge_winner(tenant: dict, challenge_id: str) -> dict | None:
    """Resolve a challenge by finding the response with the most votes.

    If multiple responses are tied for most votes, the winner is chosen
    randomly among the tied entries.  Awards 20 pts (ch['points']) to the
    winner's client record.  Marks the challenge is_resolved=1, is_active=0.

    Returns the winner dict or None if the challenge is not yet expired,
    already resolved, or has no responses.

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the challenge to resolve.
    """
    import random as _random
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    ch = fetch_one(
        f"SELECT * FROM {p}_challenges WHERE id = ? AND is_resolved = 0",
        (challenge_id,), db=db
    )
    if not ch:
        return None

    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if now < ch['expires_at']:
        return None  # challenge still running

    # ── Find winner: most votes, random tie-break ─────────────────────────
    responses = get_challenge_responses(tenant, challenge_id)
    if not responses:
        # No responses — mark resolved with no winner so it stops appearing
        execute(
            f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?",
            (challenge_id,), db=db
        )
        return None

    max_votes = max(r['favorite_count'] for r in responses)
    tied = [r for r in responses if r['favorite_count'] == max_votes]
    winner_resp = _random.choice(tied)  # random pick among tied leaders

    winner_email = winner_resp['student_email']
    winner_name  = winner_resp['student_name']
    points       = ch.get('points') or 20

    # Award 20 pts to winner's client record
    execute(
        f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE email = ?",
        (points, winner_email), db=db
    )

    # Mark challenge resolved and inactive
    execute(
        f"UPDATE {p}_challenges "
        f"SET is_resolved = 1, is_active = 0, winner_email = ?, winner_name = ? "
        f"WHERE id = ?",
        (winner_email, winner_name, challenge_id), db=db
    )

    return {
        'challenge_id':  challenge_id,
        'winner_email':  winner_email,
        'winner_name':   winner_name,
        'points_awarded': points,
        'response':      winner_resp,
    }


# ---------------------------------------------------------------------------
# Trophy / Achievement System (BigYes)
# ---------------------------------------------------------------------------

TROPHY_DEFINITIONS = [
    # (slug, name, description, icon_emoji, condition)
    # condition keys: 'points_threshold', 'challenges_won', 'responses_given',
    #                 'attendance_count', 'volunteer_count', 'first_challenge',
    #                 'challenges_accepted', 'perfect_attendance'
    {
        'slug': 'first_scene',
        'name': 'First Scene',
        'description': 'Accept your very first challenge',
        'icon': '🎬',
        'condition': {'first_challenge': True},
    },
    {
        'slug': 'first_yes',
        'name': 'First "Yes, And…"',
        'description': 'Submit your first challenge response',
        'icon': '🎭',
        'condition': {'responses_given': 1},
    },
    {
        'slug': 'challenge_5',
        'name': 'Scene Veteran',
        'description': 'Accept 5 challenges',
        'icon': '🎪',
        'condition': {'challenges_accepted': 5},
    },
    {
        'slug': 'challenge_10',
        'name': 'Stage Regular',
        'description': 'Accept 10 challenges',
        'icon': '🎯',
        'condition': {'challenges_accepted': 10},
    },
    {
        'slug': 'challenge_15',
        'name': 'Daredevil',
        'description': 'Accept 15 challenges',
        'icon': '🔥',
        'condition': {'challenges_accepted': 15},
    },
    {
        'slug': 'challenge_20',
        'name': 'Unstoppable',
        'description': 'Accept 20 challenges',
        'icon': '🌪️',
        'condition': {'challenges_accepted': 20},
    },
    {
        'slug': 'winner_1',
        'name': 'Crowd Pleaser',
        'description': 'Win your first challenge',
        'icon': '👏',
        'condition': {'challenges_won': 1},
    },
    {
        'slug': 'winner_5',
        'name': 'Five-Time Champion',
        'description': 'Win 5 challenges',
        'icon': '🥇',
        'condition': {'challenges_won': 5},
    },
    {
        'slug': 'winner_10',
        'name': 'Decathlon Victor',
        'description': 'Win 10 challenges',
        'icon': '🏆',
        'condition': {'challenges_won': 10},
    },
    {
        'slug': 'winner_15',
        'name': 'Fifteen-Laurel Star',
        'description': 'Win 15 challenges',
        'icon': '🌟',
        'condition': {'challenges_won': 15},
    },
    {
        'slug': 'winner_20',
        'name': 'Grand Champion',
        'description': 'Win 20 challenges',
        'icon': '👑',
        'condition': {'challenges_won': 20},
    },
    {
        'slug': 'rising_star',
        'name': 'Rising Star',
        'description': 'Earn 50 points total',
        'icon': '⭐',
        'condition': {'points_threshold': 50},
    },
    {
        'slug': 'improv_adept',
        'name': 'Improv Adept',
        'description': 'Earn 150 points total',
        'icon': '🌟',
        'condition': {'points_threshold': 150},
    },
    {
        'slug': 'improv_master',
        'name': 'Improv Master',
        'description': 'Earn 300 points total',
        'icon': '👑',
        'condition': {'points_threshold': 300},
    },
    {
        'slug': 'crowd_favorite',
        'name': 'Crowd Favorite',
        'description': 'Get 10 favorites on your responses',
        'icon': '💫',
        'condition': {'responses_given': 10, 'min_favorites': 10},
    },
    {
        'slug': 'social_butterfly',
        'name': 'Social Butterfly',
        'description': 'Rate 5 different challenges',
        'icon': '🦋',
        'condition': {'challenges_rated': 5},
    },
    {
        'slug': 'iron_will',
        'name': 'Iron Will',
        'description': 'Respond within 10 seconds of accepting',
        'icon': '⚡',
        'condition': {'speed_response': True},
    },
    {
        'slug': 'perfect_attendance',
        'name': 'Perfect Attendance',
        'description': 'Attend every class in a term without missing a single session',
        'icon': '📋',
        'condition': {'perfect_attendance': True},
    },
]


def _ensure_trophy_schema(tenant: dict) -> None:
    """Create the trophies table if it doesn't exist yet."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_trophies (
            id           TEXT PRIMARY KEY,
            client_email TEXT NOT NULL,
            slug         TEXT NOT NULL,
            name         TEXT NOT NULL,
            description  TEXT NOT NULL DEFAULT '',
            icon         TEXT NOT NULL DEFAULT '🏆',
            awarded_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(client_email, slug)
        )
    """)
    db.commit()


def _check_and_award_trophies(tenant: dict, client_email: str) -> list[dict]:
    # pylint: disable=too-many-locals
    """Check all trophy conditions for a student and award any newly earned trophies.

    Returns a list of newly awarded trophy dicts (empty if none new).
    """
    _ensure_trophy_schema(tenant)
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Get student data
    student = fetch_one(
        f"SELECT * FROM {p}_clients WHERE email = ?",
        (client_email,), db=db
    )
    if not student:
        return []

    points = student.get('points') or 0

    # Get existing trophy slugs for this student
    existing_rows = fetch_all(
        f"SELECT slug FROM {p}_trophies WHERE client_email = ?",
        (client_email,), db=db
    )
    existing_slugs = {r['slug'] for r in existing_rows}

    # Count challenges won by this student
    ch_won_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenges "
        f"WHERE winner_email = ? AND is_resolved = 1",
        (client_email,), db=db
    )
    challenges_won = ch_won_row['cnt'] if ch_won_row else 0

    # Count responses given
    resp_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_responses "
        f"WHERE student_email = ?",
        (client_email,), db=db
    )
    responses_given = resp_row['cnt'] if resp_row else 0

    # Count total favorites received
    fav_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings cr "
        f"JOIN {p}_challenge_responses r ON r.id = cr.response_id "
        f"WHERE r.student_email = ? AND cr.is_favorite = 1",
        (client_email,), db=db
    )
    total_favorites = fav_row['cnt'] if fav_row else 0

    # Count distinct challenges rated
    rated_row = fetch_one(
        f"SELECT COUNT(DISTINCT challenge_id) AS cnt FROM {p}_challenge_ratings "
        f"WHERE rater_email = ?",
        (client_email,), db=db
    )
    challenges_rated = rated_row['cnt'] if rated_row else 0

    # Count challenge acceptances
    acc_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances "
        f"WHERE student_email = ?",
        (client_email,), db=db
    )
    challenges_accepted = acc_row['cnt'] if acc_row else 0

    # Count attendance
    att_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_attendance a "
        f"JOIN {p}_clients c ON c.id = a.client_id "
        f"WHERE c.email = ?",
        (client_email,), db=db
    )
    attendance_count = att_row['cnt'] if att_row else 0

    # Check if any responses were submitted within 10 seconds (speed response)
    # Wrapped in try/except to tolerate barebones response tables that may
    # still be missing student_email / created_at columns before migration runs.
    try:
        speed_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances ac "
            f"JOIN {p}_challenge_responses r ON r.challenge_id = ac.challenge_id "
            f"   AND r.student_email = ac.student_email "
            f"WHERE ac.student_email = ? "
            f"   AND (julianday(r.created_at) - julianday(ac.accepted_at)) * 86400 <= 10",
            (client_email,), db=db
        )
        speed_count = speed_row['cnt'] if speed_row else 0
    except Exception:
        speed_count = 0

    newly_awarded: list[dict] = []

    for trophy in TROPHY_DEFINITIONS:
        if trophy['slug'] in existing_slugs:
            continue  # already awarded

        cond = trophy['condition']
        earned = False

        if 'points_threshold' in cond and points >= cond['points_threshold']:
            earned = True
        elif 'first_challenge' in cond and challenges_accepted >= 1:
            earned = True
        elif 'responses_given' in cond and 'min_favorites' in cond:
            if responses_given >= cond['responses_given'] and total_favorites >= cond['min_favorites']:
                earned = True
        elif 'responses_given' in cond and responses_given >= cond.get('responses_given', 1):
            earned = True
        elif 'challenges_won' in cond and challenges_won >= cond['challenges_won']:
            earned = True
        elif 'challenges_accepted' in cond and challenges_accepted >= cond['challenges_accepted']:
            earned = True
        elif 'challenges_rated' in cond and challenges_rated >= cond['challenges_rated']:
            earned = True
        elif 'speed_response' in cond and speed_count >= 1:
            earned = True
        elif 'attendance_count' in cond and attendance_count >= cond['attendance_count']:
            earned = True
        elif 'perfect_attendance' in cond:
            earned = _check_perfect_attendance(tenant, client_email)

        if earned:
            trophy_id = str(uuid.uuid4())
            execute(
                f"INSERT OR IGNORE INTO {p}_trophies "
                f"(id, client_email, slug, name, description, icon) "
                f"VALUES (?, ?, ?, ?, ?, ?)",
                (trophy_id, client_email, trophy['slug'], trophy['name'],
                 trophy['description'], trophy['icon']),
                db=db
            )
            newly_awarded.append({
                'id': trophy_id,
                'slug': trophy['slug'],
                'name': trophy['name'],
                'description': trophy['description'],
                'icon': trophy['icon'],
            })

    return newly_awarded


def close_challenge(tenant: dict, challenge_id: str) -> bool:
    """Teacher manually closes a challenge. Marks is_resolved=1, is_active=0."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch = fetch_one(f"SELECT id FROM {p}_challenges WHERE id = ? AND is_resolved = 0", (challenge_id,), db=db)
    if not ch:
        return False
    execute(f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?", (challenge_id,), db=db)
    return True


def delete_challenge(tenant: dict, challenge_id: str) -> bool:
    """Teacher deletes a challenge and all associated data."""
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch = fetch_one(f"SELECT id FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    if not ch:
        return False
    execute(f"DELETE FROM {p}_challenge_ratings WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenge_responses WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenge_acceptances WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    return True


def _check_perfect_attendance(tenant: dict, client_email: str) -> bool:
    """Check if student attended every scheduled class in the current active term without fail."""
    from datetime import date as _date
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Find the current active term
    today = _date.today().isoformat()
    current_term = fetch_one(
        f"SELECT * FROM {p}_terms WHERE start_date <= ? AND end_date >= ? ORDER BY start_date DESC LIMIT 1",
        (today, today), db=db
    )
    if not current_term:
        return False

    # Count how many scheduled class sessions this student was enrolled in during the term
    enrolled_sessions = fetch_one(
        f"SELECT COUNT(DISTINCT c.id) AS cnt "
        f"FROM {p}_enrollments e "
        f"JOIN {p}_classes c ON c.id = e.class_id AND c.is_active = 1 "
        f"JOIN {p}_clients cl ON cl.id = e.client_id AND cl.email = ? "
        f"WHERE c.term_id = ? OR (c.term_id IS NULL AND c.schedule_day != '')",
        (client_email, current_term['id']), db=db
    )
    if not enrolled_sessions or enrolled_sessions['cnt'] == 0:
        return False

    # Count how many distinct classes this student actually attended in the term
    attended = fetch_one(
        f"SELECT COUNT(DISTINCT a.class_id) AS cnt "
        f"FROM {p}_attendance a "
        f"JOIN {p}_clients c ON c.id = a.client_id AND c.email = ? "
        f"JOIN {p}_classes cl ON cl.id = a.class_id",
        (client_email,), db=db
    )
    attended_cnt = attended['cnt'] if attended else 0

    # Perfect attendance = attended all enrolled class sessions
    return attended_cnt >= enrolled_sessions['cnt']


def get_student_trophies(tenant: dict, client_email: str) -> list[dict]:
    """Return all trophies earned by a student."""
    _ensure_trophy_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_trophies WHERE client_email = ? ORDER BY awarded_at DESC",
        (client_email,), db=db
    )


def get_all_trophies(tenant: dict) -> list[dict]:
    """Return all trophy definitions with earned count per trophy."""
    _ensure_trophy_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    result = []
    for trophy in TROPHY_DEFINITIONS:
        row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_trophies WHERE slug = ?",
            (trophy['slug'],), db=db
        )
        earned_count = row['cnt'] if row else 0
        result.append({
            **trophy,
            'earned_count': earned_count,
        })
    return result


# ---------------------------------------------------------------------------
# Student Messaging Helpers (BigYes)
# ---------------------------------------------------------------------------

def send_student_message(tenant: dict, sender_email: str, sender_name: str,
                         recipient_email: str, subject: str, body: str) -> str:
    # pylint: disable=too-many-arguments
    """Send a message from one student/teacher to another.

    Reuses the existing inbox infrastructure. Returns the new message id.
    """
    return send_inbox_message(
        tenant, sender_email, sender_name,
        recipient_email, subject, body
    )


def get_sent_messages(tenant: dict, sender_email: str) -> list[dict]:
    """Return messages sent by a specific email address."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_inbox WHERE sender_email = ? ORDER BY created_at DESC",
        (sender_email,), db=db
    )


def get_students_for_messaging(
    tenant: dict,
    current_email: str,
    hidden_emails: set | None = None,
    classmates_only: bool = True,
) -> dict:
    """Return categorized list of people the current user can message.

    For student callers (``classmates_only=True``), the ``students`` bucket is
    restricted to people who share at least one enrolled class with the caller.
    Teachers and stage managers are always included regardless of shared classes.

    Args:
        tenant:          Vessel tenant dict.
        current_email:   Email of the requesting user (excluded from results).
        hidden_emails:   Set of email addresses to suppress (e.g. owner ghosts).
        classmates_only: When True, student recipients are limited to classmates
                         of the current user. Pass False to restore the old
                         all-students behaviour (e.g. for SM/teacher callers).

    Returns:
        {
            'teachers': [{'email': ..., 'name': ..., 'identity': ...}, ...],
            'students': [{'email': ..., 'name': ..., 'identity': ...}, ...],
        }
    """
    p, db = _p(tenant), _db(tenant)

    _hidden = hidden_emails or set()

    # Resolve the caller's client row so we can look up their enrollments
    caller_row = None
    if classmates_only and _table_exists(db, f'{p}_enrollments'):
        caller_row = db.execute(
            f"SELECT id FROM {p}_clients WHERE email = ? AND is_active = 1 LIMIT 1",
            (current_email,),
        ).fetchone()

    # Build the set of classmate client IDs (shared enrolled classes)
    classmate_ids: set | None = None
    if caller_row and classmates_only:
        classmate_rows = db.execute(
            f"SELECT DISTINCT e2.client_id "
            f"FROM {p}_enrollments e1 "
            f"JOIN {p}_enrollments e2 ON e2.class_id = e1.class_id "
            f"WHERE e1.client_id = ? AND e2.client_id != e1.client_id",
            (caller_row['id'],),
        ).fetchall()
        classmate_ids = {r[0] for r in classmate_rows}

    rows = fetch_all(
        f"SELECT id, email, full_name, identity FROM {p}_clients "
        f"WHERE email IS NOT NULL AND email != '' AND email != ? AND is_active = 1 "
        f"ORDER BY full_name",
        (current_email,), db=db
    )

    teachers = []
    students = []
    for r in rows:
        if r['email'] in _hidden:
            continue
        person = {'email': r['email'], 'name': r['full_name'], 'identity': r['identity']}
        if r['identity'] == 'teacher' or is_admin_type(r['identity']):
            teachers.append(person)
        else:
            # If classmate filtering is active, only include students who share a class
            if classmate_ids is not None and r['id'] not in classmate_ids:
                continue
            students.append(person)

    return {'teachers': teachers, 'students': students}


# ---------------------------------------------------------------------------
# Activity Log
# ---------------------------------------------------------------------------

def log_action(
    tenant: dict,
    actor_email: str,
    actor_name: str | None,
    actor_role: str | None,
    action: str,
    detail: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Write one audit entry to {prefix}_activity_log.

    Non-blocking: any exception is swallowed so a logging failure never
    disrupts the actual user action.

    Args:
        tenant:       Active tenant dict (provides DB connection + prefix).
        actor_email:  Email of the person performing the action.
        actor_name:   Display name of the actor (stored at write time).
        actor_role:   Role string: 'stage_manager', 'teacher', 'student', etc.
        action:       Short, snake_case verb — e.g. 'login', 'class_created'.
        detail:       Human-readable context. MUST NOT contain private message
                      bodies — log metadata only (sender, recipient, type).
        ip_address:   Remote IP, used for security review. Optional.

    Returns:
        None
    """
    try:
        p, db = _p(tenant), _db(tenant)
        db.execute(
            f"INSERT INTO {p}_activity_log "
            f"(actor_email, actor_name, actor_role, action, detail, ip_address) "
            f"VALUES (?, ?, ?, ?, ?, ?)",
            (actor_email or '', actor_name or '', actor_role or '', action, detail or '', ip_address or ''),
        )
        db.commit()
    except Exception as _log_exc:
        # Non-blocking: never surface logging errors to the user.
        # Log at ERROR level so the exception appears in production logs
        # (Render, gunicorn stderr) without raising.
        import logging as _logging
        _logging.getLogger('kotodama.activity_log').error(
            'log_action failed [%s/%s]: %s', _p(tenant) if tenant else '?', action, _log_exc,
            exc_info=True,
        )


def get_activity_log(
    tenant: dict,
    name_query: str | None = None,
    role_filter: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 500,
) -> list[dict]:
    """Fetch activity log entries with optional filters.

    Args:
        tenant:      Active tenant dict.
        name_query:  Case-insensitive substring match against actor_name or actor_email.
        role_filter: Exact match against actor_role ('stage_manager', 'teacher', 'student').
        date_from:   ISO date string 'YYYY-MM-DD' — include entries on or after this date.
        date_to:     ISO date string 'YYYY-MM-DD' — include entries on or before this date.
        limit:       Max rows returned (default 500).

    Returns:
        List of dicts with keys: id, actor_email, actor_name, actor_role, action,
        detail, ip_address, created_at. Ordered newest-first.
    """
    p, db = _p(tenant), _db(tenant)
    clauses, params = [], []

    if name_query:
        clauses.append("(LOWER(actor_name) LIKE ? OR LOWER(actor_email) LIKE ?)")
        q = f'%{name_query.lower()}%'
        params += [q, q]
    if role_filter:
        clauses.append("actor_role = ?")
        params.append(role_filter)
    if date_from:
        clauses.append("created_at >= ?")
        params.append(date_from)
    if date_to:
        # include the full end day
        clauses.append("created_at < date(?, '+1 day')")
        params.append(date_to)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)

    rows = fetch_all(
        f"SELECT id, actor_email, actor_name, actor_role, action, detail, ip_address, created_at "
        f"FROM {p}_activity_log {where} ORDER BY created_at DESC LIMIT ?",
        tuple(params),
        db=db,
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Callboard Transmission Log
# ---------------------------------------------------------------------------

def _ensure_callboard_log_schema(tenant: dict) -> None:
    """Create {p}_callboard_log if it doesn't exist.

    Each row represents one callboard blast dispatched by any user.
    The body is stored so the SM can inspect message content via the
    detail drawer.  Email address and recipient count are stored for
    the audit trail.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_callboard_log (
            id              TEXT PRIMARY KEY,
            sender_email    TEXT NOT NULL DEFAULT '',
            sender_name     TEXT NOT NULL DEFAULT '',
            sender_identity TEXT NOT NULL DEFAULT 'stage_manager',
            target_group    TEXT NOT NULL DEFAULT '',
            recipient_count INTEGER NOT NULL DEFAULT 0,
            subject         TEXT NOT NULL DEFAULT '',
            body            TEXT NOT NULL DEFAULT '',
            status          TEXT NOT NULL DEFAULT 'sent',
            created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def save_callboard_log(
    tenant: dict,
    sender_email: str,
    sender_name: str,
    sender_identity: str,
    target_group: str,
    recipient_count: int,
    subject: str,
    body: str,
    status: str = 'sent',
) -> str:
    """Insert a callboard blast record.  Returns the new log entry id.

    Parameters
    ----------
    tenant          Vessel tenant dict.
    sender_email    Email address of the user who dispatched the blast.
    sender_name     Display name of the sender.
    sender_identity Identity role string (e.g. 'stage_manager').
    target_group    Raw target value sent by the UI (e.g. 'all_members',
                    a class UUID, or 'u<client_id>').
    recipient_count Number of unique inboxes the message was delivered to.
    subject         Message subject line.
    body            Full message body (stored for SM inspection).
    status          'sent' or 'failed'.

    Returns
    -------
    str  UUID of the new callboard_log row.
    """
    import uuid as _uuid
    _ensure_callboard_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    log_id = str(_uuid.uuid4())
    db.execute(
        f"INSERT INTO {p}_callboard_log "
        f"(id, sender_email, sender_name, sender_identity, target_group, "
        f"recipient_count, subject, body, status) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (log_id, sender_email, sender_name, sender_identity, target_group,
         recipient_count, subject, body, status),
    )
    db.commit()
    return log_id


def get_callboard_logs(tenant: dict, limit: int = 200) -> list[dict]:
    """Return callboard blast log entries, newest first.

    Parameters
    ----------
    tenant  Vessel tenant dict.
    limit   Maximum number of rows to return (default 200).

    Returns
    -------
    list[dict]  Rows from {p}_callboard_log with all columns.
    """
    _ensure_callboard_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT * FROM {p}_callboard_log ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


def get_callboard_log_detail(tenant: dict, log_id: str) -> dict | None:
    """Return a single callboard log entry with per-recipient inbox thread data.

    Joins against {p}_inbox to collect read/reply state for each recipient
    that received this blast (matched on sender_email + subject + approximate
    created_at window of ±5 seconds).

    Parameters
    ----------
    tenant  Vessel tenant dict.
    log_id  UUID of the callboard_log row.

    Returns
    -------
    dict | None  Log dict with an extra 'threads' list, or None if not found.
    """
    _ensure_callboard_log_schema(tenant)
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    row = fetch_one(
        f"SELECT * FROM {p}_callboard_log WHERE id = ?", (log_id,), db=db
    )
    if not row:
        return None

    log = dict(row)

    # Collect inbox rows delivered by this blast: match sender + subject
    # within a 30-second window around the log timestamp.
    inbox_rows = fetch_all(
        f"SELECT i.id, i.recipient_email, i.is_read, i.created_at, "
        f"  c.full_name AS recipient_name "
        f"FROM {p}_inbox i "
        f"LEFT JOIN {p}_clients c ON c.email = i.recipient_email "
        f"WHERE i.sender_email = ? AND i.subject = ? "
        f"  AND ABS(JULIANDAY(i.created_at) - JULIANDAY(?)) < (30.0/86400) "
        f"ORDER BY i.created_at",
        (log['sender_email'], log['subject'], log['created_at']),
        db=db,
    )

    threads = []
    for ir in inbox_rows:
        replies = []
        if _table_exists(db, f'{p}_inbox_replies'):
            reply_rows = fetch_all(
                f"SELECT * FROM {p}_inbox_replies WHERE message_id = ? "
                f"ORDER BY created_at",
                (ir['id'],), db=db,
            )
            replies = [dict(r) for r in reply_rows]
        threads.append({
            'member_id':      ir['id'],
            'recipient_email': ir['recipient_email'],
            'recipient_name': ir['recipient_name'] or ir['recipient_email'],
            'is_read':        bool(ir['is_read']),
            'replies':        replies,
        })

    log['threads'] = threads
    return log


# ---------------------------------------------------------------------------
# Inbox Activity (all-user message overview for SM oversight)
# ---------------------------------------------------------------------------

def get_inbox_activity(tenant: dict, limit: int = 300) -> list[dict]:
    """Return all inbox messages across the vessel, newest first.

    Used by the Callboard Transmission Log 'All Inbox Activity' tab so the
    stage manager can see every message sent by any user in the system.
    The body is intentionally excluded from this list view; only metadata
    is returned (sender, recipient, subject, read state, timestamp).

    Parameters
    ----------
    tenant  Vessel tenant dict.
    limit   Maximum rows to return.

    Returns
    -------
    list[dict]  Metadata rows — id, sender_email, sender_name,
                sender_identity, recipient_email, recipient_name,
                subject, is_read, created_at.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT i.id, i.sender_email, i.sender_name, i.recipient_email, "
        f"  i.subject, i.is_read, i.created_at, "
        f"  cs.identity AS sender_identity, "
        f"  cr.full_name AS recipient_name "
        f"FROM {p}_inbox i "
        f"LEFT JOIN {p}_clients cs ON cs.email = i.sender_email "
        f"LEFT JOIN {p}_clients cr ON cr.email = i.recipient_email "
        f"ORDER BY i.created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Email Send Log (Resend / SMTP audit trail)
# ---------------------------------------------------------------------------

def _ensure_email_log_schema(tenant: dict) -> None:
    """Create {p}_email_log if it doesn't exist.

    Stores one row per transactional email dispatched via Resend or SMTP
    so the stage manager has a full audit trail of external communications.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_email_log (
            id                TEXT PRIMARY KEY,
            recipient_email   TEXT NOT NULL DEFAULT '',
            recipient_name    TEXT NOT NULL DEFAULT '',
            subject           TEXT NOT NULL DEFAULT '',
            template_slug     TEXT DEFAULT NULL,
            resend_message_id TEXT DEFAULT NULL,
            status            TEXT NOT NULL DEFAULT 'sent',
            created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def save_email_log(
    tenant: dict,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    template_slug: str | None = None,
    resend_message_id: str | None = None,
    status: str = 'sent',
) -> str:
    """Insert one external email send record.  Returns new log id.

    Parameters
    ----------
    tenant            Vessel tenant dict.
    recipient_email   Destination address.
    recipient_name    Recipient display name.
    subject           Email subject line.
    template_slug     Optional slug of the email template used.
    resend_message_id Optional message ID returned by Resend API.
    status            'sent', 'failed', or 'bounced'.

    Returns
    -------
    str  UUID of the new email_log row.
    """
    import uuid as _uuid
    _ensure_email_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    log_id = str(_uuid.uuid4())
    db.execute(
        f"INSERT INTO {p}_email_log "
        f"(id, recipient_email, recipient_name, subject, template_slug, "
        f"resend_message_id, status) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?)",
        (log_id, recipient_email, recipient_name, subject,
         template_slug, resend_message_id, status),
    )
    db.commit()
    return log_id


def get_email_logs(tenant: dict, limit: int = 200) -> list[dict]:
    """Return external email send history, newest first.

    Parameters
    ----------
    tenant  Vessel tenant dict.
    limit   Maximum rows to return.

    Returns
    -------
    list[dict]  All columns from {p}_email_log.
    """
    _ensure_email_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT * FROM {p}_email_log ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Email Templates (for Resend integration)
# ---------------------------------------------------------------------------

def _ensure_email_templates_schema(tenant: dict) -> None:
    """Create {p}_email_templates if it doesn't exist.

    Each row stores one reusable email template that will be passed to
    the Resend API.  html_body should use BigYes design language tokens
    rendered inline for maximum email-client compatibility.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_email_templates (
            id           TEXT PRIMARY KEY,
            slug         TEXT NOT NULL UNIQUE,
            name         TEXT NOT NULL DEFAULT '',
            subject      TEXT NOT NULL DEFAULT '',
            preview_text TEXT NOT NULL DEFAULT '',
            html_body    TEXT NOT NULL DEFAULT '',
            is_active    INTEGER NOT NULL DEFAULT 1,
            created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def get_email_templates(tenant: dict) -> list[dict]:
    """Return all email templates ordered alphabetically by name.

    Parameters
    ----------
    tenant  Vessel tenant dict.

    Returns
    -------
    list[dict]  All columns from {p}_email_templates.
    """
    _ensure_email_templates_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT * FROM {p}_email_templates ORDER BY name",
        (), db=db,
    )
    return [dict(r) for r in rows]


def upsert_email_template(
    tenant: dict,
    slug: str,
    name: str,
    subject: str,
    html_body: str,
    preview_text: str = '',
    is_active: bool = True,
    template_id: str | None = None,
) -> str:
    """Create or update an email template by slug.

    If a row with the given slug exists it is updated in-place; otherwise a
    new row is inserted.  Returns the template id.

    Parameters
    ----------
    tenant        Vessel tenant dict.
    slug          Unique machine-readable identifier (e.g. 'welcome_email').
    name          Human-readable display name.
    subject       Email subject line (may contain template variables like
                  {{first_name}}).
    html_body     Full HTML email body using BigYes inline styles.
    preview_text  Short preview snippet shown in email client inboxes.
    is_active     Whether the template is available for use.
    template_id   If provided, update that specific row regardless of slug.

    Returns
    -------
    str  UUID of the created or updated template row.
    """
    import uuid as _uuid
    _ensure_email_templates_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    # Resolve existing by template_id override or by slug
    existing = None
    if template_id:
        existing = fetch_one(
            f"SELECT id FROM {p}_email_templates WHERE id = ?",
            (template_id,), db=db,
        )
    if not existing:
        existing = fetch_one(
            f"SELECT id FROM {p}_email_templates WHERE slug = ?",
            (slug,), db=db,
        )

    if existing:
        tid = existing['id']
        db.execute(
            f"UPDATE {p}_email_templates "
            f"SET slug=?, name=?, subject=?, html_body=?, preview_text=?, "
            f"    is_active=?, updated_at=CURRENT_TIMESTAMP "
            f"WHERE id=?",
            (slug, name, subject, html_body, preview_text, int(is_active), tid),
        )
        db.commit()
        return tid
    else:
        tid = str(_uuid.uuid4())
        db.execute(
            f"INSERT INTO {p}_email_templates "
            f"(id, slug, name, subject, html_body, preview_text, is_active) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tid, slug, name, subject, html_body, preview_text, int(is_active)),
        )
        db.commit()
        return tid