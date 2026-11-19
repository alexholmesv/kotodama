"""vessel_engine/modules/showcases/db.py — showcase units: schema and CRUD.

A class can run all year and feed several showcases. Its sessions are grouped into
showcase units by date range (a session belongs to the unit whose range contains its
date, so no per-session assignment is stored). Each unit carries its own attendance
requirement, either a percentage of the unit's sessions or a fixed number of sessions.

Table prefix `{p}` is the vessel's own validated prefix (see vessel_engine.db._helpers._p);
every value is bound as a parameter.
"""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.showcases.showcase_db import delete_unit_children, ensure_showcase_schema
from vessel_engine.modules.showcases.validation import (
    DEFAULT_THRESHOLD_TYPE,
    DEFAULT_THRESHOLD_VALUE,
    ShowcaseNotFoundError,
    ShowcaseUnitError,
    clean_date_range,
    clean_name,
    clean_threshold,
    find_overlap,
)

EDITABLE_FIELDS = ("name", "start_date", "end_date", "threshold_type", "threshold_value")
OVERLAP_MESSAGE = "Dates overlap with the showcase unit '{name}' ({start} to {end})."


# ── Schema ───────────────────────────────────────────────────────────────────
def ensure_schema(tenant: dict) -> None:
    """Additive, idempotent: units table + classes.has_showcases flag. Safe on every call."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_showcase_units (
            id              TEXT PRIMARY KEY,
            class_id        TEXT NOT NULL,
            name            TEXT NOT NULL,
            start_date      TEXT NOT NULL,
            end_date        TEXT NOT NULL,
            threshold_type  TEXT NOT NULL DEFAULT '{DEFAULT_THRESHOLD_TYPE}',
            threshold_value INTEGER NOT NULL DEFAULT {DEFAULT_THRESHOLD_VALUE},
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_showcase_units_class "
               f"ON {p}_showcase_units (class_id)")
    class_columns = {row[1] for row in db.execute(f"PRAGMA table_info({p}_classes)")}
    if "has_showcases" not in class_columns:
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN has_showcases INTEGER NOT NULL DEFAULT 0")
    db.commit()
    ensure_showcase_schema(tenant)


# ── Class switch ─────────────────────────────────────────────────────────────
def get_has_showcases(tenant: dict, class_id: str) -> bool:
    """True when the class has showcases switched on. Unknown class -> ShowcaseUnitError."""
    ensure_schema(tenant)
    row = fetch_one(f"SELECT has_showcases FROM {_p(tenant)}_classes WHERE id = ?",
                    (class_id,), db=_db(tenant))
    if row is None:
        raise ShowcaseNotFoundError("Class not found.")
    return bool(row["has_showcases"])


def set_has_showcases(tenant: dict, class_id: str, enabled: bool) -> None:
    """Switch showcases on or off for a class. Turning off keeps all units (non-destructive)."""
    get_has_showcases(tenant, class_id)  # raises when the class does not exist
    execute(f"UPDATE {_p(tenant)}_classes SET has_showcases = ? WHERE id = ?",
            (1 if enabled else 0, class_id), db=_db(tenant))


# ── Units ────────────────────────────────────────────────────────────────────
def list_units(tenant: dict, class_id: str) -> list[dict]:
    """All showcase units of a class, earliest first."""
    ensure_schema(tenant)
    return fetch_all(f"SELECT * FROM {_p(tenant)}_showcase_units WHERE class_id = ? "
                     f"ORDER BY start_date, end_date", (class_id,), db=_db(tenant))


def get_unit(tenant: dict, unit_id: str) -> dict | None:
    """One unit by id, or None."""
    ensure_schema(tenant)
    return fetch_one(f"SELECT * FROM {_p(tenant)}_showcase_units WHERE id = ?",
                     (unit_id,), db=_db(tenant))


def find_unit_for_day(tenant: dict, class_id: str, day: str) -> dict | None:
    """The unit of the class whose date range contains `day` (ISO), or None."""
    ensure_schema(tenant)
    return fetch_one(f"SELECT * FROM {_p(tenant)}_showcase_units WHERE class_id = ? "
                     f"AND start_date <= ? AND end_date >= ?", (class_id, day, day), db=_db(tenant))


def create_unit(tenant: dict, class_id: str, name: str, start_date: str, end_date: str,
                threshold_type: str = DEFAULT_THRESHOLD_TYPE,
                threshold_value=DEFAULT_THRESHOLD_VALUE) -> dict:
    """Validate and insert a unit; return the stored row.

    Raises:
        ShowcaseUnitError: invalid input, unknown class, or dates overlapping another unit
            of the same class.
    """
    get_has_showcases(tenant, class_id)  # raises when the class does not exist
    fields = _clean_fields(name, start_date, end_date, threshold_type, threshold_value)
    _reject_overlap(list_units(tenant, class_id), fields["start_date"], fields["end_date"])
    unit_id = str(uuid.uuid4())
    execute(f"INSERT INTO {_p(tenant)}_showcase_units "
            f"(id, class_id, name, start_date, end_date, threshold_type, threshold_value) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?)",
            (unit_id, class_id, fields["name"], fields["start_date"], fields["end_date"],
             fields["threshold_type"], fields["threshold_value"]), db=_db(tenant))
    return get_unit(tenant, unit_id)


def update_unit(tenant: dict, unit_id: str, **changes) -> dict:
    """Change any of EDITABLE_FIELDS on a unit; fields not passed stay as they are.

    Raises:
        ShowcaseUnitError: unknown unit, unknown field, invalid value, or overlapping dates.
    """
    unit = get_unit(tenant, unit_id)
    if unit is None:
        raise ShowcaseNotFoundError("Showcase unit not found.")
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise ShowcaseUnitError(f"Cannot edit: {', '.join(sorted(unknown))}.")
    merged = {**{field: unit[field] for field in EDITABLE_FIELDS}, **changes}
    fields = _clean_fields(**merged)
    others = list_units(tenant, unit["class_id"])
    _reject_overlap(others, fields["start_date"], fields["end_date"], exclude_id=unit_id)
    assignments = ", ".join(f"{field} = ?" for field in EDITABLE_FIELDS)
    execute(f"UPDATE {_p(tenant)}_showcase_units SET {assignments} WHERE id = ?",
            (*[fields[field] for field in EDITABLE_FIELDS], unit_id), db=_db(tenant))
    return get_unit(tenant, unit_id)


def delete_unit(tenant: dict, unit_id: str) -> bool:
    """Delete a unit with its showcase, sign-ups and overrides. Attendance and awards are never touched. Returns False when the unit did not exist."""
    if get_unit(tenant, unit_id) is None:
        return False
    execute(f"DELETE FROM {_p(tenant)}_showcase_units WHERE id = ?", (unit_id,), db=_db(tenant))
    delete_unit_children(tenant, unit_id)
    return True


# ── Internal ─────────────────────────────────────────────────────────────────
def _clean_fields(name, start_date, end_date, threshold_type, threshold_value) -> dict:
    """Validate all editable fields together; return them normalised."""
    start, end = clean_date_range(start_date, end_date)
    kind, value = clean_threshold(threshold_type, threshold_value)
    return {"name": clean_name(name), "start_date": start, "end_date": end,
            "threshold_type": kind, "threshold_value": value}


def _reject_overlap(units: list[dict], start: str, end: str, exclude_id: str | None = None) -> None:
    """Raise ShowcaseUnitError naming the clashing unit when the range overlaps one."""
    clash = find_overlap(units, start, end, exclude_id)
    if clash:
        raise ShowcaseUnitError(OVERLAP_MESSAGE.format(
            name=clash["name"], start=clash["start_date"], end=clash["end_date"]))
