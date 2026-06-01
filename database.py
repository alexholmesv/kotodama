import os
import sqlite3

_PLATFORM_DB_PATH = lambda: os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')
_INSTANCES_DIR = lambda: os.environ.get('INSTANCES_DIR', 'instances')


def _connect(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ---------------------------------------------------------------------------
# Flask g-scoped connections (use inside request handlers)
# ---------------------------------------------------------------------------

def get_platform_db() -> sqlite3.Connection:
    from flask import g
    if 'platform_db' not in g:
        g.platform_db = _connect(_PLATFORM_DB_PATH())
    return g.platform_db


def close_platform_db(error=None):
    from flask import g
    db = g.pop('platform_db', None)
    if db is not None:
        db.close()


def get_tenant_db(slug: str) -> sqlite3.Connection:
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
    from flask import g
    for db in getattr(g, '_tenant_dbs', {}).values():
        db.close()


# ---------------------------------------------------------------------------
# Direct connection factories (use in standalone scripts outside Flask context)
# ---------------------------------------------------------------------------

def open_platform_db() -> sqlite3.Connection:
    return _connect(_PLATFORM_DB_PATH())


def open_tenant_db(slug: str) -> sqlite3.Connection:
    db_path = os.path.join(_INSTANCES_DIR(), slug, f'{slug}.db')
    return _connect(db_path)


# ---------------------------------------------------------------------------
# Parameterized query helpers
# All queries must use positional ? placeholders — never string interpolation.
# ---------------------------------------------------------------------------

def execute(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> None:
    conn = db if db is not None else get_platform_db()
    conn.execute(sql, params)
    conn.commit()


def execute_returning_lastrowid(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> int:
    conn = db if db is not None else get_platform_db()
    cur = conn.execute(sql, params)
    conn.commit()
    return cur.lastrowid


def fetch_one(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> dict | None:
    conn = db if db is not None else get_platform_db()
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row else None


def fetch_all(sql: str, params: tuple = (), db: sqlite3.Connection = None) -> list[dict]:
    conn = db if db is not None else get_platform_db()
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def execute_many(sql: str, params_list: list[tuple], db: sqlite3.Connection = None) -> None:
    conn = db if db is not None else get_platform_db()
    conn.executemany(sql, params_list)
    conn.commit()
