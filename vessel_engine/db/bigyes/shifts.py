# ── BigYes — Shifts Domain ────────────────────────────────────────────────────
"""Volunteer shift management for the BigYes vessel.

Covers: schema migration helpers (status column, second Bar slot backfill),
shift roster retrieval, stage-manager assignment, student accept/decline
responses, and per-student shift view.
"""
import uuid

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p, _table_exists


# ── Schema Migration Helpers ──────────────────────────────────────────────────

def _ensure_shift_status_col(tenant: dict) -> None:
    """Idempotently add status column to volunteer_shifts table if missing.

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({p}_volunteer_shifts)")}
    if 'status' not in cols:
        try:
            db.execute(
                f"ALTER TABLE {p}_volunteer_shifts "
                f"ADD COLUMN status TEXT NOT NULL DEFAULT 'accepted'"
            )
            db.commit()
        except Exception:
            pass  # column already present (race or prior migration)


def _ensure_bar_slots(tenant: dict) -> None:
    """Idempotently backfill a second Bar slot for every existing show.

    Any show that has exactly one Bar row in ``{p}_volunteer_shifts`` receives a
    second one so the roster matches the default shift template
    (Door × 1, Bar × 2, House Manager × 1). Shows with zero or already two+
    Bar slots are left untouched.

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts') or not _table_exists(db, f'{p}_shows'):
        return
    # Count Bar slots per show; insert the missing slot where count == 1.
    rows = fetch_all(
        f"SELECT show_id, COUNT(*) AS bar_count "
        f"FROM {p}_volunteer_shifts WHERE role = 'Bar' GROUP BY show_id",
        db=db
    )
    for row in rows:
        if row['bar_count'] < 2:
            for _ in range(2 - row['bar_count']):
                shift_id = f"vs_{uuid.uuid4().hex[:8]}"
                execute(
                    f"INSERT INTO {p}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                    (shift_id, row['show_id'], 'Bar'), db=db
                )


# ── Shift Roster ──────────────────────────────────────────────────────────────

def get_shifts(tenant: dict) -> list[dict]:
    """Return all volunteer shift rows, enriched with the assigned student's name.

    Joins ``{p}_clients`` so that ``student_name`` is always populated when a
    student is assigned, regardless of whether that client is filtered from the
    runtime ``users`` context list (e.g. soft-deleted or owner-ghost rows).
    Runs migration helpers on every call so the table stays consistent.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of shift dicts, each including a ``student_name`` key (str or None).
    """
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return []
    _ensure_shift_status_col(tenant)
    _ensure_bar_slots(tenant)  # backfill second Bar slot for pre-existing shows
    return fetch_all(
        f"SELECT vs.*, c.full_name AS student_name "
        f"FROM {p}_volunteer_shifts vs "
        f"LEFT JOIN {p}_clients c ON c.id = vs.student_id "
        f"ORDER BY vs.show_id, vs.id",
        db=db
    )


# ── Assignment ────────────────────────────────────────────────────────────────

def assign_shift(tenant: dict, shift_id: str, student_id: str | None) -> bool:
    """Assign a student to a shift (stage manager action). Sets status='requested'.

    When student_id is None the slot is cleared and status is reset to
    'accepted' (treated as "open/unclaimed" by the UI).

    Args:
        tenant:     Vessel tenant dict.
        shift_id:   Shift UUID to assign.
        student_id: Student UUID to assign, or None to clear the slot.
    Returns:
        True if the shift was found and updated; False otherwise.
    """
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return False
    shift = fetch_one(
        f"SELECT * FROM {p}_volunteer_shifts WHERE id = ?", (shift_id,), db=db
    )
    if not shift:
        return False
    if student_id:
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = ?, status = 'requested' WHERE id = ?",
            (student_id, shift_id), db=db
        )
    else:
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = NULL, status = 'accepted' WHERE id = ?",
            (shift_id,), db=db
        )
    return True


def respond_shift(tenant: dict, shift_id: str, student_id: str, status: str) -> bool:
    """Student accepts or declines a requested shift assignment.

    Only transitions a shift that is currently in 'requested' state and whose
    student_id matches the caller. On decline the student_id is cleared so the
    slot becomes available again.

    Args:
        tenant:     Vessel tenant dict.
        shift_id:   Shift UUID.
        student_id: Student UUID (must match the shift's assigned student_id).
        status:     'accepted' or 'declined'.
    Returns:
        True if the shift was found, matched the student, and was updated.
    """
    if status not in ('accepted', 'declined'):
        return False
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return False
    shift = fetch_one(
        f"SELECT * FROM {p}_volunteer_shifts "
        f"WHERE id = ? AND student_id = ? AND status = 'requested'",
        (shift_id, student_id), db=db
    )
    if not shift:
        return False
    execute(
        f"UPDATE {p}_volunteer_shifts SET status = ? WHERE id = ?",
        (status, shift_id), db=db
    )
    if status == 'declined':
        # Clear the student so the slot is free again
        execute(
            f"UPDATE {p}_volunteer_shifts SET student_id = NULL WHERE id = ?",
            (shift_id,), db=db
        )
    return True


# ── Per-Student View ──────────────────────────────────────────────────────────

def get_student_shifts(tenant: dict, student_id: str) -> list[dict]:
    """Return shifts where a student is assigned (requested or accepted).

    Joins against {p}_shows to include show metadata (title, day, time, date)
    for display in the student dashboard.

    Args:
        tenant:     Vessel tenant dict.
        student_id: UUID of the student client row.
    Returns:
        List of shift dicts with show metadata; ordered by show date and time.
    """
    p, db = _p(tenant), _db(tenant)
    _ensure_shift_status_col(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return []
    return fetch_all(
        f"SELECT vs.*, s.title AS show_title, s.day, s.time, s.date "
        f"FROM {p}_volunteer_shifts vs "
        f"JOIN {p}_shows s ON s.id = vs.show_id "
        f"WHERE vs.student_id = ? ORDER BY s.date, s.time",
        (student_id,), db=db
    )
