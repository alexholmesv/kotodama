# ── Schedule Domain ──────────────────────────────────────────────────────────
"""Classes, attendance, belt promotions, terms, and calendar helpers.

Covers: class CRUD, attendance recording/querying, belt promotion lifecycle,
academic terms, weekly calendar view, and per-class enrollment queries.
"""
import uuid
from datetime import date as _date, datetime, timedelta, timezone

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p, _table_exists


# ── Terms ────────────────────────────────────────────────────────────────────

def _ensure_terms_schema(tenant: dict) -> None:
    """Create the terms table and term_id column on classes if missing."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_terms (
            id         TEXT PRIMARY KEY,
            name       TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date   TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({p}_classes)")}
    if 'term_id' not in cols:
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN term_id TEXT REFERENCES {p}_terms(id)")
    db.commit()


def get_terms(tenant: dict) -> list[dict]:
    """Return all terms ordered by start_date.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of term row dicts.
    """
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(f"SELECT * FROM {p}_terms ORDER BY start_date", db=db)


def upsert_term(tenant: dict, term_id: str, start_date: str, end_date: str) -> bool:
    """Update start/end dates for an existing term.

    Args:
        tenant:     Vessel tenant dict.
        term_id:    UUID of the term to update.
        start_date: ISO date string (YYYY-MM-DD).
        end_date:   ISO date string (YYYY-MM-DD).
    Returns:
        True if a row was updated, False if term_id not found.
    """
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_terms SET start_date=?, end_date=? WHERE id=?",
        (start_date, end_date, term_id), db=db
    )
    return db.execute("SELECT changes()").fetchone()[0] > 0


def seed_default_terms(tenant: dict) -> None:
    """Insert four default 2026 terms if the terms table is empty.

    Args:
        tenant: Vessel tenant dict.
    """
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if db.execute(f"SELECT COUNT(*) FROM {p}_terms").fetchone()[0]:
        return  # already seeded
    defaults = [
        (f"{p}_term_winter", 'Winter 2026', '2026-01-01', '2026-03-15'),
        (f"{p}_term_spring", 'Spring 2026', '2026-03-16', '2026-06-30'),
        (f"{p}_term_summer", 'Summer 2026', '2026-07-01', '2026-09-15'),
        (f"{p}_term_autumn", 'Autumn 2026', '2026-09-16', '2026-12-31'),
    ]
    for tid, name, start, end in defaults:
        db.execute(
            f"INSERT OR IGNORE INTO {p}_terms (id, name, start_date, end_date) VALUES (?,?,?,?)",
            (tid, name, start, end)
        )
    db.commit()


# ── Classes ──────────────────────────────────────────────────────────────────

def get_classes(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return vessel classes ordered by schedule_day then schedule_time.

    Args:
        tenant:           Vessel tenant dict.
        include_inactive: Include is_active=0 classes when True.
    Returns:
        List of class row dicts.
    """
    p, db = _p(tenant), _db(tenant)
    conds = [] if include_inactive else ["is_active = 1"]
    if _class_cols(db, p) & {'deleted_at'}:
        conds.append("deleted_at IS NULL")  # soft-deleted classes never listed
    sql = f"SELECT * FROM {p}_classes"
    sql += (" WHERE " + " AND ".join(conds)) if conds else ""
    sql += " ORDER BY schedule_day, schedule_time"
    return fetch_all(sql, db=db)


def _class_cols(db, p: str) -> set:
    """Column names of {p}_classes (tolerates vessels that lack newer columns)."""
    return {r[1] for r in db.execute(f"PRAGMA table_info({p}_classes)")}


def ensure_min_attendees(tenant: dict) -> None:
    """Additive, idempotent: add classes.min_attendees (sign-ups needed to run)."""
    p, db = _p(tenant), _db(tenant)
    if "min_attendees" not in _class_cols(db, p):
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN min_attendees INTEGER")


def remove_class(tenant: dict, class_id: str) -> None:
    """Soft-delete: hide the class (deleted_at set, is_active 0). Sessions/attendance are kept."""
    from datetime import datetime, timezone
    p, db = _p(tenant), _db(tenant)
    if "deleted_at" not in _class_cols(db, p):
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN deleted_at TEXT")
    execute(f"UPDATE {p}_classes SET deleted_at = ?, is_active = 0 WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), class_id), db=db)


def get_class(tenant: dict, class_id: str) -> dict | None:
    """Return a single class row by UUID, or None if not found.

    Args:
        tenant:   Vessel tenant dict.
        class_id: UUID of the class row.
    Returns:
        Row dict or None.
    """
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_classes WHERE id = ?", (class_id,), db=db)


def create_class(tenant: dict, name: str, instructor: str = None,
                 schedule_day: str = None, schedule_time: str = None,
                 capacity: int = None) -> str:
    """Insert a new class row and return the generated UUID.

    Args:
        tenant:        Vessel tenant dict.
        name:          Class name.
        instructor:    Optional instructor name.
        schedule_day:  Day of week (e.g. 'Monday').
        schedule_time: Time string (e.g. '18:00').
        capacity:      Optional max headcount.
    Returns:
        UUID string of the created row.
    """
    p, db = _p(tenant), _db(tenant)
    class_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_classes (id, name, instructor, schedule_day, schedule_time, capacity) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (class_id, name, instructor, schedule_day, schedule_time, capacity), db=db
    )
    return class_id


def update_class(tenant: dict, class_id: str, **fields) -> None:
    """Update a subset of class fields by UUID.

    Args:
        tenant:   Vessel tenant dict.
        class_id: UUID of the target row.
        **fields: Keyword args restricted to the allowed column set.
    """
    p, db = _p(tenant), _db(tenant)
    allowed = {'name', 'title', 'instructor', 'instructor_id',
               'schedule_day', 'schedule_time', 'capacity', 'is_active', 'term_id', 'min_attendees'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    if 'min_attendees' in fields:
        ensure_min_attendees(tenant)
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_classes SET {set_clause} WHERE id = ?",
        (*fields.values(), class_id), db=db
    )


def get_schedule_by_day(tenant: dict) -> dict[str, list]:
    """Return active classes grouped by day-of-week.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict mapping day name → list of class row dicts.
    """
    classes = get_classes(tenant)
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    result: dict[str, list] = {d: [] for d in days}
    for c in classes:
        day = c.get('schedule_day')
        if day in result:
            result[day].append(c)
    return result


# ── Attendance ────────────────────────────────────────────────────────────────

def record_attendance(tenant: dict, client_id: str,
                      class_id: str = None, notes: str = None) -> str:
    """Insert an attendance record and award one point to the member.

    Args:
        tenant:    Vessel tenant dict.
        client_id: UUID of the attending member.
        class_id:  Optional UUID of the attended class.
        notes:     Optional free-text notes.
    Returns:
        UUID of the created attendance row.
    """
    p, db = _p(tenant), _db(tenant)
    att_id = str(uuid.uuid4())
    try:
        execute(
            f"INSERT INTO {p}_attendance (id, client_id, class_id, notes) VALUES (?, ?, ?, ?)",
            (att_id, client_id, class_id, notes), db=db
        )
        execute(
            f"UPDATE {p}_clients SET points = COALESCE(points, 0) + 1 WHERE id = ?",
            (client_id,), db=db
        )
    except Exception:
        pass  # table may not exist for non-schedule archetypes
    return att_id


def get_attendance(tenant: dict, client_id: str = None, limit: int = 100) -> list[dict]:
    """Return attendance records joined with member and class names.

    Args:
        tenant:    Vessel tenant dict.
        client_id: Filter to a single member when provided.
        limit:     Maximum rows to return.
    Returns:
        List of attendance row dicts; empty list if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        if client_id:
            return fetch_all(
                f"SELECT a.*, c.full_name AS member_name, cl.name AS class_name "
                f"FROM {p}_attendance a "
                f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
                f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
                f"WHERE a.client_id = ? ORDER BY a.checked_in_at DESC LIMIT ?",
                (client_id, limit), db=db
            )
        return fetch_all(
            f"SELECT a.*, c.full_name AS member_name, cl.name AS class_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
            f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
            f"ORDER BY a.checked_in_at DESC LIMIT ?",
            (limit,), db=db
        )
    except Exception:
        return []


def get_attendance_for_class(tenant: dict, class_id: str, limit: int = 50) -> list[dict]:
    """Return attendance records for a specific class.

    Args:
        tenant:   Vessel tenant dict.
        class_id: UUID of the class to filter by.
        limit:    Maximum rows to return.
    Returns:
        List of attendance row dicts; empty list if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"SELECT a.*, c.full_name AS member_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
            f"WHERE a.class_id = ? ORDER BY a.checked_in_at DESC LIMIT ?",
            (class_id, limit), db=db
        )
    except Exception:
        return []


def get_attendance_stats(tenant: dict) -> dict:
    """Return check-in counts for today, this week, this month, and all time.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict with keys: today, this_week, this_month, total.
    """
    p, db = _p(tenant), _db(tenant)
    today = _date.today()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    month_start = today.replace(day=1).isoformat()
    today_str = today.isoformat()

    def _count(where: str, params: tuple = ()) -> int:
        row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_attendance WHERE {where}", params, db=db
        )
        return row['cnt'] if row else 0

    return {
        'today':      _count("DATE(checked_in_at) = ?", (today_str,)),
        'this_week':  _count("DATE(checked_in_at) >= ?", (week_start,)),
        'this_month': _count("DATE(checked_in_at) >= ?", (month_start,)),
        'total':      _count("1=1"),
    }


# ── Belt Promotions (dojo archetype) ─────────────────────────────────────────

def get_belt_promotions(tenant: dict, limit: int = 20) -> list[dict]:
    """Return recent belt promotions joined with member names.

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of promotion row dicts; empty list if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"SELECT bp.*, c.full_name AS member_name "
            f"FROM {p}_belt_promotions bp "
            f"JOIN {p}_clients c ON c.id = bp.client_id "
            f"ORDER BY bp.promoted_at DESC LIMIT ?",
            (limit,), db=db
        )
    except Exception:
        return []


def record_promotion(tenant: dict, client_id: str, to_belt: str,
                     to_belt_color: str = None, to_belt_border: str = None,
                     instructor: str = None, notes: str = None) -> str:
    """Insert a belt promotion row, deriving from_belt from the previous record.

    Args:
        tenant:         Vessel tenant dict.
        client_id:      UUID of the member being promoted.
        to_belt:        Target belt name.
        to_belt_color:  Optional hex color for the belt UI badge.
        to_belt_border: Optional hex border color for the belt UI badge.
        instructor:     Optional name of the promoting instructor.
        notes:          Optional promotion notes.
    Returns:
        UUID of the created promotion row.
    """
    p, db = _p(tenant), _db(tenant)
    last = fetch_one(
        f"SELECT to_belt FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
        (client_id,), db=db
    )
    from_belt = last['to_belt'] if last else None
    promo_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_belt_promotions "
        f"(id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (promo_id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes),
        db=db
    )
    return promo_id


def get_belt_distribution(tenant: dict) -> dict[str, int]:
    """Return a count of active members at each belt level.

    Uses the most recent promotion per member to determine current belt.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict mapping belt name → member count; empty dict if table absent.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        rows = fetch_all(
            f"SELECT to_belt, COUNT(*) AS cnt "
            f"FROM {p}_belt_promotions "
            f"WHERE id IN (SELECT MAX(id) FROM {p}_belt_promotions GROUP BY client_id) "
            f"GROUP BY to_belt",
            db=db
        )
        return {r['to_belt']: r['cnt'] for r in rows}
    except Exception:
        return {}


def get_client_current_belt(tenant: dict, client_id: str) -> dict | None:
    """Return the most recent belt promotion row for a member.

    Args:
        tenant:    Vessel tenant dict.
        client_id: UUID of the member.
    Returns:
        Promotion row dict or None if no promotions recorded.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_one(
            f"SELECT * FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
            (client_id,), db=db
        )
    except Exception:
        return None


# ── Weekly Calendar ───────────────────────────────────────────────────────────

def get_weekly_calendar(tenant: dict) -> list[dict]:
    """Return a 7-element list of day dicts for the dashboard calendar widget.

    Each element covers one day of the current ISO week (Mon–Sun) and includes
    the classes scheduled on that day.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of 7 dicts, each with keys:
        full, short, iso, date_label, is_today, classes.
    """
    today = _date.today()
    monday = today - timedelta(days=today.weekday())
    day_names  = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    short_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    all_classes = get_classes(tenant)
    class_by_day: dict[str, list] = {d: [] for d in day_names}
    for c in all_classes:
        day = c.get('schedule_day') or ''
        if day in class_by_day:
            class_by_day[day].append(c)

    week_days = []
    for i, (full, short) in enumerate(zip(day_names, short_names)):
        iso = (monday + timedelta(days=i)).isoformat()
        week_days.append({
            'full':       full,
            'short':      short,
            'iso':        iso,
            'date_label': (monday + timedelta(days=i)).strftime('%-d %b'),
            'is_today':   iso == today.isoformat(),
            'classes':    class_by_day[full],
        })
    return week_days


# ── Enrolled Members ──────────────────────────────────────────────────────────

def get_enrolled_members_for_class(tenant: dict, class_id: str) -> list[dict]:
    """Return active members enrolled in a specific class.

    Args:
        tenant:   Vessel tenant dict.
        class_id: UUID of the class to query.
    Returns:
        List of client row dicts (id, full_name, email, is_active);
        empty list if enrollment table absent.
    """
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"SELECT c.id, c.full_name, c.email, c.is_active "
            f"FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1 ORDER BY c.full_name",
            (class_id,), db=db
        )
    except Exception:
        return []
