# ── BigYes — Ticket Tiers Domain ──────────────────────────────────────────────
"""Persisted ticket tiers for BigYes shows (Phase 6.12b).

A ticket tier is one priced line of a show's box office — e.g. "Early Bird,
40 × €12". Tiers belong to a show; deleting the show deletes its tiers.
Field names match what admin.html's Show Costs & Fees drawer sends and reads:
label, tier_type, quantity, unit_price.
"""
import uuid

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p

# Tier types admin.html knows how to badge; anything else is stored as 'other'.
TIER_TYPES = frozenset({'full_price', 'door', 'discount', 'other'})
DEFAULT_TIER_TYPE = 'other'
DEFAULT_TIER_LABEL = 'Standard'

# Columns update_ticket_tier() may change. id/show_id are immutable.
_UPDATABLE_FIELDS = ('label', 'tier_type', 'quantity', 'unit_price')


# ── Schema Bootstrap ──────────────────────────────────────────────────────────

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


# ── Reads ─────────────────────────────────────────────────────────────────────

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


# ── Writes ────────────────────────────────────────────────────────────────────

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
