# ── BigYes — Shows Domain ─────────────────────────────────────────────────────
"""Show and show-type CRUD for the BigYes vessel.

Covers: show type lookups, show creation (with default volunteer shifts and
optional cast), show updates, and single/bulk deletion.
"""
import uuid

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p, _table_exists
from vessel_engine.db.bigyes.ticket_tiers import delete_ticket_tiers_for_show

# Default volunteer shift roles auto-created with every new show.
_DEFAULT_SHIFT_ROLES = ['Door', 'Bar', 'Bar', 'House Manager']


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
