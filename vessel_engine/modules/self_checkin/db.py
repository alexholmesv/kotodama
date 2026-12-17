"""Tables for self check-in (additive, idempotent)."""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p


def ensure_schema(tenant: dict) -> None:
    p, db = _p(tenant), _db(tenant)
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_checkin_codes ("
               f"class_id TEXT NOT NULL, session_date TEXT NOT NULL, code TEXT NOT NULL, "
               f"created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (class_id, session_date))")
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_self_checkins ("
               f"id TEXT PRIMARY KEY, client_id TEXT NOT NULL, class_id TEXT NOT NULL, session_date TEXT NOT NULL, "
               f"ip TEXT, checked_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
               f"UNIQUE (client_id, class_id, session_date))")
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_checkin_fails ("
               f"client_id TEXT NOT NULL, class_id TEXT NOT NULL, session_date TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, "
               f"PRIMARY KEY (client_id, class_id, session_date))")
    db.commit()


def get_code(tenant: dict, class_id: str, day: str):
    row = fetch_one(f"SELECT code FROM {_p(tenant)}_checkin_codes WHERE class_id = ? AND session_date = ?",
                    (class_id, day), db=_db(tenant))
    return row["code"] if row else None


def codes_used_since(tenant: dict, since_day: str) -> list[dict]:
    """Every code handed out for a session on or after `since_day` (any class): code, last_day."""
    return fetch_all(f"SELECT code, MAX(session_date) AS last_day FROM {_p(tenant)}_checkin_codes "
                     f"WHERE session_date >= ? GROUP BY code", (since_day,), db=_db(tenant))


def last_use_of_all(tenant: dict) -> dict:
    """{code: last session_date} over the whole table (fallback when every word was used recently)."""
    return {r["code"]: r["last_day"] for r in fetch_all(
        f"SELECT code, MAX(session_date) AS last_day FROM {_p(tenant)}_checkin_codes GROUP BY code", db=_db(tenant))}


def put_code(tenant: dict, class_id: str, day: str, code: str) -> str:
    """Store the code unless one exists already (two teachers opening the page get the same code); return the winner."""
    execute(f"INSERT OR IGNORE INTO {_p(tenant)}_checkin_codes (class_id, session_date, code) VALUES (?, ?, ?)",
            (class_id, day, code), db=_db(tenant))
    return get_code(tenant, class_id, day)


def wrong_count(tenant: dict, client_id: str, class_id: str, day: str) -> int:
    row = fetch_one(f"SELECT n FROM {_p(tenant)}_checkin_fails WHERE client_id = ? AND class_id = ? AND session_date = ?",
                    (client_id, class_id, day), db=_db(tenant))
    return row["n"] if row else 0


def add_wrong(tenant: dict, client_id: str, class_id: str, day: str) -> int:
    p, db = _p(tenant), _db(tenant)
    execute(f"INSERT INTO {p}_checkin_fails (client_id, class_id, session_date, n) VALUES (?, ?, ?, 1) "
            f"ON CONFLICT (client_id, class_id, session_date) DO UPDATE SET n = n + 1",
            (client_id, class_id, day), db=db)
    return wrong_count(tenant, client_id, class_id, day)


def record_self_checkin(tenant: dict, client_id: str, class_id: str, day: str, ip: str | None) -> None:
    execute(f"INSERT OR IGNORE INTO {_p(tenant)}_self_checkins (id, client_id, class_id, session_date, ip) "
            f"VALUES (?, ?, ?, ?, ?)", (str(uuid.uuid4()), client_id, class_id, day, ip), db=_db(tenant))


def self_checkins_for(tenant: dict, class_id: str, day: str) -> list[dict]:
    """Who checked themselves in to this class day: client_id, checked_in_at (UTC), ip. Earliest first."""
    return fetch_all(f"SELECT client_id, checked_in_at, ip FROM {_p(tenant)}_self_checkins "
                     f"WHERE class_id = ? AND session_date = ? ORDER BY checked_in_at, rowid",
                     (class_id, day), db=_db(tenant))
