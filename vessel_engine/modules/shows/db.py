"""Database layer for the Shows feature (vessel_engine/modules/shows/).

Covers show-type lookups, show CRUD (with default volunteer shifts and
optional cast), and ticket-tier CRUD. Migrated from
``vessel_engine/db/bigyes/shows.py`` + ``vessel_engine/db/bigyes/ticket_tiers.py``
as part of Phase 14.2 (vessel modularity) — see areas/module-architecture.md
in project memory.

Schema is created lazily via ``_ensure_shows_schema``/``_ensure_ticket_tier_schema``,
same self-healing convention as ``challenges``/``trophies``: write functions call
it before touching the tables, so a vessel that enables this module after
provisioning (rather than at provisioning time) still gets working tables with
no separate migration step. Read functions keep the original ``_table_exists``
guard instead (return empty rather than create) so a disabled vessel's shared
context code (finance.py, settings.py, context.py) can call them without ever
causing the tables to spring into existence.
"""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p, _table_exists

# Default volunteer shift roles auto-created with every new show.
_DEFAULT_SHIFT_ROLES = ['Door', 'Bar', 'Bar', 'House Manager']


# ── Schema ──────────────────────────────────────────────────────────────────

def _ensure_shows_schema(tenant: dict) -> None:
    """Create show_types/shows/show_cast tables if absent (additive, idempotent).

    Same 3 tables that used to be created unconditionally in db_init.py for
    every vessel; now created only when the shows module is actually enabled
    (write path) or already present on a pre-existing vessel like BigYes.
    Separate db.execute() calls per table, matching the convention used by
    challenges/class_tracker's own _ensure_*_schema functions.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_show_types (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL UNIQUE,
            poster_url TEXT,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_shows (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            day TEXT,
            time TEXT,
            show_type_id TEXT REFERENCES {p}_show_types(id),
            date TEXT,
            cost TEXT,
            capacity INTEGER DEFAULT 0,
            tickets_sold INTEGER DEFAULT 0,
            revenue_override REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_show_cast (
            show_id TEXT NOT NULL REFERENCES {p}_shows(id) ON DELETE CASCADE,
            performer_id TEXT NOT NULL REFERENCES {p}_clients(id) ON DELETE CASCADE,
            PRIMARY KEY (show_id, performer_id)
        )
    """)
    db.commit()


# ── Show Types ────────────────────────────────────────────────────────────────

def get_show_types(tenant: dict) -> list[dict]:
    """Return all show types ordered by title.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of show_type row dicts; empty list if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_show_types'):
        return []
    return fetch_all(f"SELECT * FROM {p}_show_types ORDER BY title", db=db)


# ── Shows ─────────────────────────────────────────────────────────────────────

def get_shows(tenant: dict, upcoming_only: bool = False) -> list[dict]:
    """Return shows ordered by date and time.

    Args:
        tenant:        Vessel tenant dict.
        upcoming_only: When True, return only shows on or after today.
    Returns:
        List of show row dicts; empty list if table absent.
    """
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


def get_show(tenant: dict, show_id: str) -> dict | None:
    """Return one show row by ID, or None if it doesn't exist (or table absent)."""
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_shows'):
        return None
    return fetch_one(f"SELECT * FROM {p}_shows WHERE id = ?", (show_id,), db=db)


def create_show(tenant: dict, title: str, day: str = None, time: str = None,
                show_type_id: str = None, date: str = None, cost: str = None,
                capacity: int = 0, cast_ids: list = None) -> str:
    """Insert a new show with default volunteer shifts and optional cast.

    Automatically creates _DEFAULT_SHIFT_ROLES volunteer_shifts rows and
    any provided cast rows in show_cast.

    Args:
        tenant:       Vessel tenant dict.
        title:        Show title.
        day:          Day-of-week label (e.g. 'Friday').
        time:         Time string (e.g. '20:00').
        show_type_id: Optional FK to show_types.
        date:         ISO date string (YYYY-MM-DD).
        cost:         Ticket cost string (displayed as-is).
        capacity:     Maximum audience headcount.
        cast_ids:     Optional list of performer client UUIDs.
    Returns:
        ID of the created show row (prefixed 'sh_').
    """
    _ensure_shows_schema(tenant)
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
    """Update a subset of show fields by ID.

    Args:
        tenant:  Vessel tenant dict.
        show_id: ID of the target show row.
        **fields: Keyword args restricted to the allowed column set.
    """
    _ensure_shows_schema(tenant)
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
    """Hard-delete a show and its associated shifts, cast and ticket-tier rows.

    Args:
        tenant:  Vessel tenant dict.
        show_id: ID of the show to delete.
    """
    _ensure_shows_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts WHERE show_id = ?", (show_id,), db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast WHERE show_id = ?", (show_id,), db=db)
    delete_ticket_tiers_for_show(tenant, show_id)
    execute(f"DELETE FROM {p}_shows WHERE id = ?", (show_id,), db=db)


def delete_all_shows(tenant: dict) -> int:
    """Hard-delete all shows, shifts, cast and ticket-tier rows for this vessel.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Number of show rows deleted.
    """
    _ensure_shows_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts", db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast", db=db)
    delete_ticket_tiers_for_show(tenant)
    row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_shows", db=db)
    count = row['cnt'] if row else 0
    execute(f"DELETE FROM {p}_shows", db=db)
    return count


# ── Ticket Tiers ──────────────────────────────────────────────────────────────
# Migrated verbatim from vessel_engine/db/bigyes/ticket_tiers.py (Phase 6.12b
# persisted tiers). Field names match what admin.html's Show Costs & Fees
# drawer sends/reads: label, tier_type, quantity, unit_price.

# Tier types admin.html knows how to badge; anything else is stored as 'other'.
TIER_TYPES = frozenset({'full_price', 'door', 'discount', 'other'})
DEFAULT_TIER_TYPE = 'other'
DEFAULT_TIER_LABEL = 'Standard'

# Columns update_ticket_tier() may change. id/show_id are immutable.
_UPDATABLE_FIELDS = ('label', 'tier_type', 'quantity', 'unit_price')


def _ensure_ticket_tier_schema(tenant: dict) -> None:
    """Create the ticket_tiers table if it doesn't exist yet (idempotent).

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_ticket_tiers (
            id          TEXT PRIMARY KEY,
            show_id     TEXT NOT NULL REFERENCES {p}_shows(id) ON DELETE CASCADE,
            label       TEXT NOT NULL,
            tier_type   TEXT NOT NULL,
            quantity    INTEGER NOT NULL DEFAULT 0,
            unit_price  REAL NOT NULL DEFAULT 0,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(
        f"CREATE INDEX IF NOT EXISTS {p}_ticket_tiers_show ON {p}_ticket_tiers(show_id)"
    )
    db.commit()


def _normalise_tier_type(tier_type: str | None) -> str:
    """Return tier_type if it is a known type, otherwise DEFAULT_TIER_TYPE."""
    return tier_type if tier_type in TIER_TYPES else DEFAULT_TIER_TYPE


def get_ticket_tiers(tenant: dict, show_id: str) -> list[dict]:
    """Return a show's ticket tiers, oldest first (the order they were added).

    Args:
        tenant:  Vessel tenant dict.
        show_id: ID of the owning show.
    Returns:
        List of tier dicts {id, show_id, label, tier_type, quantity, unit_price, created_at}.
    """
    _ensure_ticket_tier_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_ticket_tiers WHERE show_id = ? ORDER BY created_at, rowid",
        (show_id,), db=db
    )


def get_ticket_tier(tenant: dict, tier_id: str) -> dict | None:
    """Return one ticket tier by ID, or None if it doesn't exist."""
    _ensure_ticket_tier_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_ticket_tiers WHERE id = ?", (tier_id,), db=db)


def add_ticket_tier(tenant: dict, show_id: str, label: str, tier_type: str,
                    quantity: int, unit_price: float) -> dict:
    """Insert a ticket tier for a show and return the stored row.

    Caller is responsible for confirming the show exists and for validating
    quantity/unit_price. Blank label falls back to DEFAULT_TIER_LABEL; unknown
    tier_type falls back to DEFAULT_TIER_TYPE.

    Returns:
        The inserted tier dict, as get_ticket_tier() would return it.
    """
    _ensure_ticket_tier_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    tier_id = f"tt_{uuid.uuid4().hex[:8]}"
    execute(
        f"INSERT INTO {p}_ticket_tiers (id, show_id, label, tier_type, quantity, unit_price) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (tier_id, show_id, (label or '').strip() or DEFAULT_TIER_LABEL,
         _normalise_tier_type(tier_type), int(quantity), float(unit_price)),
        db=db
    )
    return get_ticket_tier(tenant, tier_id)


def update_ticket_tier(tenant: dict, tier_id: str, **fields) -> bool:
    """Update a subset of a tier's fields. Unknown keys are ignored.

    Returns:
        True if a row was updated; False if the tier doesn't exist or no
        updatable field was supplied.
    """
    fields = {k: v for k, v in fields.items() if k in _UPDATABLE_FIELDS}
    if 'tier_type' in fields:
        fields['tier_type'] = _normalise_tier_type(fields['tier_type'])
    if not fields or get_ticket_tier(tenant, tier_id) is None:
        return False
    p, db = _p(tenant), _db(tenant)
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_ticket_tiers SET {set_clause} WHERE id = ?",
        (*fields.values(), tier_id), db=db
    )
    return True


def delete_ticket_tier(tenant: dict, tier_id: str) -> bool:
    """Hard-delete one ticket tier.

    Returns:
        True if a row was deleted; False if the tier didn't exist.
    """
    if get_ticket_tier(tenant, tier_id) is None:
        return False
    p, db = _p(tenant), _db(tenant)
    execute(f"DELETE FROM {p}_ticket_tiers WHERE id = ?", (tier_id,), db=db)
    return True


def delete_ticket_tiers_for_show(tenant: dict, show_id: str | None = None) -> None:
    """Delete one show's tiers, or every tier in the vessel when show_id is None.

    Called by delete_show()/delete_all_shows() — SQLite only honours the
    ON DELETE CASCADE above when PRAGMA foreign_keys is on for the connection,
    so child rows are cleared explicitly, matching shifts and cast.
    """
    _ensure_ticket_tier_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if show_id is None:
        execute(f"DELETE FROM {p}_ticket_tiers", db=db)
    else:
        execute(f"DELETE FROM {p}_ticket_tiers WHERE show_id = ?", (show_id,), db=db)
