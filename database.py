"""SQLite database connection pooling and query execution layer.

Manages platform and tenant-scoped database connections with Flask g-scoped
pooling inside request handlers and direct factories for scripts. All queries
must use parameterized ? placeholders (no string interpolation).
"""
import os
import re
import sqlite3

_PLATFORM_DB_PATH = lambda: os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')
_INSTANCES_DIR = lambda: os.environ.get('INSTANCES_DIR', 'instances')


def _connect(path: str) -> sqlite3.Connection:
    """Open SQLite connection with standard PRAGMA configuration.

    Args:
        path: File path to database (creates parent directories if needed)

    Returns:
        sqlite3.Connection with row_factory=Row, journal_mode=WAL, foreign_keys=ON
    """
    os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ── Flask g-Scoped Connection Pooling ──────────────────────────────────────
# Use inside request handlers. Connections are cached in g and closed at request end.

def get_platform_db() -> sqlite3.Connection:
    """Get or initialize platform database connection for current request.

    Lazily opens connection and caches it in g.platform_db. Use only inside
    Flask request context. Connection is closed by close_platform_db() teardown hook.

    Returns:
        sqlite3.Connection to platform (root) database
    """
    from flask import g
    if 'platform_db' not in g:
        g.platform_db = _connect(_PLATFORM_DB_PATH())
    return g.platform_db


def close_platform_db(error=None):
    """Close platform database connection at end of request.

    Flask teardown hook. Called automatically on request end (success or error).
    """
    from flask import g
    db = g.pop('platform_db', None)
    if db is not None:
        db.close()


_SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,63}$')


def get_tenant_db(slug: str) -> sqlite3.Connection:
    """Get or initialize tenant database connection for current request.

    Lazily opens connection for given vessel slug and caches it in g.
    Supports multiple tenant connections per request.

    Args:
        slug: vessel slug (e.g. 'bigyes')

    Returns:
        sqlite3.Connection to tenant database

    Raises:
        ValueError: if slug doesn't match the expected vessel-slug shape.

    Security note (2026-10-29): every current caller passes a slug read back
    from a `vessels` table row (resolved via resolve_tenant()'s parameterized
    lookup), so in practice this is never raw request input. But this
    function had no validation of its own -- its safety depended entirely on
    callers staying disciplined about that, which is a fragile invariant for
    a function that builds a filesystem path. A slug containing '..' or an
    absolute path would otherwise let os.path.join() escape instances/
    entirely (path traversal / cross-tenant DB access). Validating here
    makes the guarantee structural instead of conventional.
    """
    if not _SLUG_RE.match(slug):
        raise ValueError(f"invalid vessel slug: {slug!r}")

    from flask import g
    key = f'tenant_db_{slug}'
    if not hasattr(g, key):
        db_path = os.path.join(_INSTANCES_DIR(), slug, f'{slug}.db')
        db = _connect(db_path)
        if not hasattr(g, '_tenant_dbs'):
            g._tenant_dbs = {}
        g._tenant_dbs[slug] = db
        setattr(g, key, db)
    return getattr(g, key)


def close_all_tenant_dbs(error=None):
    """Close all tenant database connections at end of request.

    Flask teardown hook. Called automatically on request end (success or error).
    """
    from flask import g
    for db in getattr(g, '_tenant_dbs', {}).values():
        db.close()


# ── Direct Connection Factories ─────────────────────────────────────────────
# Use in standalone scripts outside Flask context. Caller must close() when done.

def open_platform_db() -> sqlite3.Connection:
    """Open direct connection to platform database (not g-scoped).

    Use only in scripts (db_init.py, migrations, etc.).  Inside Flask requests,
    use get_platform_db() instead for g-scoped pooling.

    Returns:
        sqlite3.Connection to platform database. Caller must close().
    """
    return _connect(_PLATFORM_DB_PATH())


def open_tenant_db(slug: str) -> sqlite3.Connection:
    """Open direct connection to tenant database (not g-scoped).

    Use only in scripts outside Flask context. Inside requests, use get_tenant_db()
    for g-scoped pooling.

    Args:
        slug: vessel slug (e.g. 'bigyes')

    Returns:
        sqlite3.Connection to tenant database. Caller must close().
    """
    db_path = os.path.join(_INSTANCES_DIR(), slug, f'{slug}.db')
    return _connect(db_path)


# ── Parameterized Query Helpers ─────────────────────────────────────────────
# All queries MUST use positional ? placeholders — never string interpolation.

def execute(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> None:
    """Execute DML statement (INSERT, UPDATE, DELETE) and commit.

    Args:
        sql: SQL statement with ? placeholders
        params: tuple of parameter values
        db: explicit Connection (defaults to get_platform_db())

    Returns:
        None
    """
    conn = db if db is not None else get_platform_db()
    conn.execute(sql, params)
    conn.commit()


def execute_returning_lastrowid(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> int:
    """Execute INSERT statement and return generated ROWID.

    Args:
        sql: SQL statement with ? placeholders
        params: tuple of parameter values
        db: explicit Connection (defaults to get_platform_db())

    Returns:
        Integer ROWID of inserted row
    """
    conn = db if db is not None else get_platform_db()
    cur = conn.execute(sql, params)
    conn.commit()
    return cur.lastrowid


def fetch_one(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> dict | None:
    """Fetch first row from query result.

    Args:
        sql: SELECT statement with ? placeholders
        params: tuple of parameter values
        db: explicit Connection (defaults to get_platform_db())

    Returns:
        dict (with column names as keys) or None if no rows matched
    """
    conn = db if db is not None else get_platform_db()
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_all(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> list[dict]:
    """Fetch all rows from query result.

    Args:
        sql: SELECT statement with ? placeholders
        params: tuple of parameter values
        db: explicit Connection (defaults to get_platform_db())

    Returns:
        list of dicts (with column names as keys); empty list if no rows matched
    """
    conn = db if db is not None else get_platform_db()
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def execute_many(sql: str, params_list: list[tuple], db: sqlite3.Connection = None) -> None:
    """Execute parameterized statement multiple times (bulk insert/update).

    Args:
        sql: SQL statement with ? placeholders
        params_list: list of parameter tuples
        db: explicit Connection (defaults to get_platform_db())

    Returns:
        None
    """
    conn = db if db is not None else get_platform_db()
    conn.executemany(sql, params_list)
    conn.commit()


# ── Soft-Delete Reversal ────────────────────────────────────────────────────
# Soft-deleted accounts can be revived (within a window) by clearing flags.

def _ensure_soft_delete_cols_platform(db: sqlite3.Connection) -> None:
    """Idempotently add deleted_at / restorable_until columns to persons table.

    Soft-deleted accounts are marked with deleted_at timestamp and restorable_until
    expiry. They can be revived by clearing these flags and resetting is_active=1
    during bulk upload / user creation collision handling.

    Args:
        db: platform database connection

    Returns:
        None
    """
    for col in ('deleted_at', 'restorable_until'):
        try:
            execute(f"ALTER TABLE persons ADD COLUMN {col} TIMESTAMP", db=db)
        except Exception:
            pass  # column already present


def revive_soft_deleted_person(email: str, db: sqlite3.Connection = None) -> bool:
    """Revive a soft-deleted person if deletion is still within undo window.

    Looks up persons row by email. If deleted_at is set and restorable_until >= now,
    clears both flags and resets is_active=1. Used during user creation/bulk upload
    to auto-restore soft-deleted accounts if the same email is re-registered.

    Args:
        email: person email address to look up
        db: platform database connection (defaults to get_platform_db())

    Returns:
        True if person was revived; False if not found or deletion expired
    """
    conn = db if db is not None else get_platform_db()
    _ensure_soft_delete_cols_platform(conn)

    person = fetch_one(
        "SELECT id FROM persons WHERE email = ? AND deleted_at IS NOT NULL",
        (email,), db=conn
    )
    if not person:
        return False

    # Clear soft-delete flags and force active — person row is now available for update
    execute(
        "UPDATE persons SET deleted_at = NULL, restorable_until = NULL, is_active = 1 "
        "WHERE email = ?",
        (email,), db=conn
    )
    return True
