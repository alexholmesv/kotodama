"""Confession storage.

A row holds only the text and whether it is hidden. No timestamp, address or visitor id is
stored, so an entry cannot be matched to the person who wrote it.
"""
from database import execute, execute_returning_lastrowid, fetch_all
from vessel_engine.db._helpers import _db, _p

SCREEN_LIMIT = 500


def _table(tenant: dict) -> str:
    return f"{_p(tenant)}_confessions"


def ensure_schema(tenant: dict) -> None:
    execute(f"CREATE TABLE IF NOT EXISTS {_table(tenant)} ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, "
            "hidden INTEGER NOT NULL DEFAULT 0)", db=_db(tenant))


def add_confession(tenant: dict, body: str) -> int:
    ensure_schema(tenant)
    return execute_returning_lastrowid(f"INSERT INTO {_table(tenant)} (body) VALUES (?)",
                                       (body,), db=_db(tenant))


def list_visible(tenant: dict) -> list[dict]:
    """The newest visible entries, newest first."""
    ensure_schema(tenant)
    return fetch_all(f"SELECT id, body FROM {_table(tenant)} WHERE hidden = 0 ORDER BY id DESC LIMIT ?",
                     (SCREEN_LIMIT,), db=_db(tenant))


def list_all(tenant: dict) -> list[dict]:
    """Every entry, hidden ones included, newest first."""
    ensure_schema(tenant)
    return fetch_all(f"SELECT id, body, hidden FROM {_table(tenant)} ORDER BY id DESC", db=_db(tenant))


def delete_all(tenant: dict) -> None:
    """Erase every entry. secure_delete overwrites the freed pages in the database file."""
    ensure_schema(tenant)
    _db(tenant).execute('PRAGMA secure_delete = ON')
    execute(f"DELETE FROM {_table(tenant)}", db=_db(tenant))
    _db(tenant).execute('PRAGMA wal_checkpoint(TRUNCATE)')


def set_hidden(tenant: dict, confession_id: int, hidden: bool) -> None:
    ensure_schema(tenant)
    execute(f"UPDATE {_table(tenant)} SET hidden = ? WHERE id = ?",
            (int(hidden), confession_id), db=_db(tenant))
