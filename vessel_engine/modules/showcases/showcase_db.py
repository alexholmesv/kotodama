"""vessel_engine/modules/showcases/showcase_db.py — the showcase of a unit, its sign-ups,
staff overrides and awards.

One showcase per unit. A unit without a saved showcase reads as the defaults (date TBA, no
venue, sign-ups open); nothing is written until staff save something. Rules such as "only
eligible students may sign up" live in the service layer, not here: this file only stores.
Table prefix `{p}` is the vessel's own validated prefix; every value is bound as a parameter.
"""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.showcases.validation import clean_notes, clean_show_date, clean_venue

DEFAULT_SHOWCASE = {"show_date": None, "venue": "", "notes": "", "signups_closed": 0}


# ── Schema ───────────────────────────────────────────────────────────────────
def ensure_showcase_schema(tenant: dict) -> None:
    """Additive, idempotent: showcases, sign-ups, overrides and awards tables."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_showcases (
        unit_id TEXT PRIMARY KEY, show_date TEXT, venue TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '', signups_closed INTEGER NOT NULL DEFAULT 0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_showcase_signups (
        id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, client_id TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE (unit_id, client_id))""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_showcase_overrides (
        unit_id TEXT NOT NULL, client_id TEXT NOT NULL, set_by TEXT NOT NULL DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (unit_id, client_id))""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_showcase_awards (
        unit_id TEXT NOT NULL, client_id TEXT NOT NULL, kind TEXT NOT NULL,
        points INTEGER NOT NULL DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (unit_id, client_id, kind))""")
    db.commit()


# ── The showcase ─────────────────────────────────────────────────────────────
def get_showcase(tenant: dict, unit_id: str) -> dict:
    """The unit's showcase, or the defaults when staff have not saved one yet."""
    ensure_showcase_schema(tenant)
    row = fetch_one(f"SELECT * FROM {_p(tenant)}_showcases WHERE unit_id = ?", (unit_id,), db=_db(tenant))
    return row or {"unit_id": unit_id, **DEFAULT_SHOWCASE}


def save_showcase(tenant: dict, unit_id: str, show_date=None, venue="", notes="") -> dict:
    """Validate and store date / venue / notes (blank date = TBA). Sign-up state is kept.

    Raises:
        ShowcaseUnitError: invalid date, venue or notes.
    """
    values = (clean_show_date(show_date), clean_venue(venue), clean_notes(notes))
    ensure_showcase_schema(tenant)
    execute(f"INSERT INTO {_p(tenant)}_showcases (unit_id, show_date, venue, notes) VALUES (?, ?, ?, ?) "
            f"ON CONFLICT(unit_id) DO UPDATE SET show_date = excluded.show_date, venue = excluded.venue, "
            f"notes = excluded.notes, updated_at = CURRENT_TIMESTAMP", (unit_id, *values), db=_db(tenant))
    return get_showcase(tenant, unit_id)


def set_signups_closed(tenant: dict, unit_id: str, closed: bool) -> dict:
    """Close or reopen sign-ups; students already signed up stay signed up."""
    ensure_showcase_schema(tenant)
    execute(f"INSERT INTO {_p(tenant)}_showcases (unit_id, signups_closed) VALUES (?, ?) "
            f"ON CONFLICT(unit_id) DO UPDATE SET signups_closed = excluded.signups_closed, "
            f"updated_at = CURRENT_TIMESTAMP", (unit_id, 1 if closed else 0), db=_db(tenant))
    return get_showcase(tenant, unit_id)


# ── Sign-ups ─────────────────────────────────────────────────────────────────
def add_signup(tenant: dict, unit_id: str, client_id: str) -> bool:
    """Sign a student up. Returns False when they already were (idempotent)."""
    ensure_showcase_schema(tenant)
    db = _db(tenant)
    cur = db.execute(f"INSERT OR IGNORE INTO {_p(tenant)}_showcase_signups (id, unit_id, client_id) "
                     f"VALUES (?, ?, ?)", (str(uuid.uuid4()), unit_id, client_id))
    db.commit()
    if cur.rowcount == 1:
        from vessel_engine.modules.trophy_scheme.exclusive import on_showcase_signup  # Early Bird (no-op if module off)
        on_showcase_signup(tenant, unit_id, client_id)
    return cur.rowcount == 1


def remove_signup(tenant: dict, unit_id: str, client_id: str) -> bool:
    """Withdraw a student. Returns False when they were not signed up."""
    ensure_showcase_schema(tenant)
    db = _db(tenant)
    cur = db.execute(f"DELETE FROM {_p(tenant)}_showcase_signups WHERE unit_id = ? AND client_id = ?",
                     (unit_id, client_id))
    db.commit()
    return cur.rowcount == 1


def list_signups(tenant: dict, unit_id: str) -> list[dict]:
    """Signed-up students, in sign-up order: [{client_id, full_name, email, created_at}]."""
    ensure_showcase_schema(tenant)
    p = _p(tenant)
    return fetch_all(
        f"SELECT s.client_id, c.full_name, c.email, s.created_at FROM {p}_showcase_signups s "
        f"LEFT JOIN {p}_clients c ON c.id = s.client_id WHERE s.unit_id = ? "
        f"ORDER BY s.created_at, s.id", (unit_id,), db=_db(tenant))


def is_signed_up(tenant: dict, unit_id: str, client_id: str) -> bool:
    ensure_showcase_schema(tenant)
    return fetch_one(f"SELECT 1 AS x FROM {_p(tenant)}_showcase_signups WHERE unit_id = ? AND client_id = ?",
                     (unit_id, client_id), db=_db(tenant)) is not None


# ── Overrides ────────────────────────────────────────────────────────────────
def set_override(tenant: dict, unit_id: str, client_id: str, set_by: str = "") -> bool:
    """Staff mark a student eligible regardless of attendance. False when already overridden."""
    ensure_showcase_schema(tenant)
    db = _db(tenant)
    cur = db.execute(f"INSERT OR IGNORE INTO {_p(tenant)}_showcase_overrides (unit_id, client_id, set_by) "
                     f"VALUES (?, ?, ?)", (unit_id, client_id, set_by))
    db.commit()
    return cur.rowcount == 1


def clear_override(tenant: dict, unit_id: str, client_id: str) -> bool:
    ensure_showcase_schema(tenant)
    db = _db(tenant)
    cur = db.execute(f"DELETE FROM {_p(tenant)}_showcase_overrides WHERE unit_id = ? AND client_id = ?",
                     (unit_id, client_id))
    db.commit()
    return cur.rowcount == 1


def list_override_ids(tenant: dict, unit_id: str) -> set[str]:
    ensure_showcase_schema(tenant)
    rows = fetch_all(f"SELECT client_id FROM {_p(tenant)}_showcase_overrides WHERE unit_id = ?",
                     (unit_id,), db=_db(tenant))
    return {row["client_id"] for row in rows}


# ── Awards ───────────────────────────────────────────────────────────────────
def grant_award(tenant: dict, unit_id: str, client_id: str, kind: str, points: int) -> bool:
    """Give an award once per student, unit and kind, adding `points` to the student.

    The award row and the points change in one transaction. Returns False (and adds nothing)
    when the student already has this award, so calling it again is always safe.
    """
    ensure_showcase_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    cur = db.execute(f"INSERT OR IGNORE INTO {p}_showcase_awards (unit_id, client_id, kind, points) "
                     f"VALUES (?, ?, ?, ?)", (unit_id, client_id, kind, points))
    if cur.rowcount == 1:
        db.execute(f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE id = ?", (points, client_id))
    db.commit()
    return cur.rowcount == 1


def list_awards(tenant: dict, unit_id: str, client_id: str | None = None) -> list[dict]:
    """Awards of a unit (optionally of one student): [{client_id, kind, points}]."""
    ensure_showcase_schema(tenant)
    sql = f"SELECT client_id, kind, points FROM {_p(tenant)}_showcase_awards WHERE unit_id = ?"
    params: tuple = (unit_id,)
    if client_id:
        sql, params = sql + " AND client_id = ?", (unit_id, client_id)
    return fetch_all(sql + " ORDER BY created_at", params, db=_db(tenant))


def total_award_points(tenant: dict, client_id: str) -> int:
    """Points a student earned from showcase awards, across every unit (awards outlive deleted units)."""
    ensure_showcase_schema(tenant)
    row = fetch_one(f"SELECT COALESCE(SUM(points), 0) AS total FROM {_p(tenant)}_showcase_awards WHERE client_id = ?",
                    (client_id,), db=_db(tenant))
    return int(row["total"])


# ── Cleanup ──────────────────────────────────────────────────────────────────
def delete_unit_children(tenant: dict, unit_id: str) -> None:
    """Remove a deleted unit's showcase, sign-ups and overrides. Awards stay (never clawed back)."""
    ensure_showcase_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    for table in ("showcases", "showcase_signups", "showcase_overrides"):
        db.execute(f"DELETE FROM {p}_{table} WHERE unit_id = ?", (unit_id,))
    db.commit()
