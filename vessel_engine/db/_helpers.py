# ── Shared DB Helpers ───────────────────────────────────────────────────────
"""Private helpers shared across all vessel_engine/db domain modules.

These are implementation details — import them within this package only.
"""
from database import get_tenant_db, fetch_one, execute, fetch_all


def _db(tenant: dict):
    """Return the SQLite connection for this vessel."""
    return get_tenant_db(tenant.get('vessel_slug') or tenant['slug'])


def _p(tenant: dict) -> str:
    """Return the table-name prefix for this vessel."""
    return tenant.get('arcana_tier') or tenant.get('schema_prefix', '')


def _table_exists(db, table_name: str) -> bool:
    """Return True if table_name exists in the given SQLite connection."""
    row = fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,), db=db
    )
    return row is not None


def _ledger_table(tenant: dict) -> str:
    """Return the correct financial ledger table name, supporting both old and new schema.

    Prefers {prefix}_wealth_tapestry when it exists; falls back to
    {prefix}_financial_ledger for vessels provisioned before the rename.
    """
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_wealth_tapestry'):
        return f'{p}_wealth_tapestry'
    return f'{p}_financial_ledger'


def _ensure_soft_delete_cols(db, table_name: str) -> None:
    """Idempotently add deleted_at / restorable_until columns to a table.

    SQLite does not support ADD COLUMN IF NOT EXISTS, so the OperationalError
    raised when the column already exists is intentionally suppressed.
    """
    for col in ('deleted_at', 'restorable_until'):
        try:
            execute(f"ALTER TABLE {table_name} ADD COLUMN {col} TIMESTAMP", db=db)
        except Exception:
            pass  # column already present
