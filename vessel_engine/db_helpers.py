"""
Tenant-aware DB helpers for the vessel engine.
All table names are built from schema_prefix (trusted internal value, never user input).
All parameter bindings use positional ? placeholders exclusively.
"""
import uuid
from database import get_tenant_db, fetch_one, fetch_all, execute


def _db(tenant: dict):
    return get_tenant_db(tenant.get('vessel_slug') or tenant['slug'])


def _p(tenant: dict) -> str:
    return tenant.get('arcana_tier') or tenant['schema_prefix']


def _ledger_table(tenant: dict) -> str:
    """Return the correct financial table name, supporting both old and new schema."""
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_wealth_tapestry'):
        return f'{p}_wealth_tapestry'
    return f'{p}_financial_ledger'


# ---------------------------------------------------------------------------
# Clients / Members / Students
# ---------------------------------------------------------------------------

def get_clients(tenant: dict, include_inactive: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_clients WHERE identity != 'trainer'"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY created_at DESC"
    return fetch_all(sql, db=db)


def get_client(tenant: dict, client_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_clients WHERE id = ?", (client_id,), db=db)


def create_client(tenant: dict, full_name: str, email: str = None,
                  phone: str = None, notes: str = None,
                  trainer_id: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    client_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, notes, trainer_id) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (client_id, full_name, email, phone, notes, trainer_id), db=db
    )
    return client_id


def update_client(tenant: dict, client_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {'full_name', 'email', 'phone', 'notes', 'is_active', 'trainer_id', 'identity', 'points', 'bio'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_clients SET {set_clause} WHERE id = ?",
        (*fields.values(), client_id), db=db
    )


# ---------------------------------------------------------------------------
# Trainers (gym archetype)
# ---------------------------------------------------------------------------

def get_trainers(tenant: dict, include_inactive: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_clients WHERE identity = 'trainer'"
    if not include_inactive:
        sql += " AND is_active = 1"
    sql += " ORDER BY full_name"
    try:
        return fetch_all(sql, db=db)
    except Exception:
        return []


def create_trainer(tenant: dict, full_name: str, email: str = None,
                   phone: str = None, bio: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    trainer_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_clients (id, full_name, email, phone, bio, identity, role_type) "
        f"VALUES (?, ?, ?, ?, ?, 'trainer', 'Trainer')",
        (trainer_id, full_name, email, phone, bio), db=db
    )
    return trainer_id


# ---------------------------------------------------------------------------
# Attendance (gym archetype)
# ---------------------------------------------------------------------------

def record_attendance(tenant: dict, client_id: str,
                      class_id: str = None, notes: str = None) -> str:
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
        pass
    return att_id


def get_attendance(tenant: dict, client_id: str = None, limit: int = 100) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    try:
        if client_id:
            return fetch_all(
                f"SELECT a.*, c.full_name as member_name, cl.name as class_name "
                f"FROM {p}_attendance a "
                f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
                f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
                f"WHERE a.client_id = ? ORDER BY a.checked_in_at DESC LIMIT ?",
                (client_id, limit), db=db
            )
        return fetch_all(
            f"SELECT a.*, c.full_name as member_name, cl.name as class_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_clients c ON c.id = a.client_id "
            f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
            f"ORDER BY a.checked_in_at DESC LIMIT ?",
            (limit,), db=db
        )
    except Exception:
        return []


def get_client_current_belt(tenant: dict, client_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_one(
            f"SELECT * FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
            (client_id,), db=db
        )
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Terms
# ---------------------------------------------------------------------------

def _ensure_terms_schema(tenant: dict) -> None:
    """Create by_terms table and term_id column on by_classes if missing."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_terms (
            id   TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date   TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Add term_id column to by_classes if it doesn't exist yet
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({p}_classes)")}
    if 'term_id' not in cols:
        db.execute(f"ALTER TABLE {p}_classes ADD COLUMN term_id TEXT REFERENCES {p}_terms(id)")
    db.commit()


def get_terms(tenant: dict) -> list[dict]:
    """Return all terms ordered by start_date."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(f"SELECT * FROM {p}_terms ORDER BY start_date", db=db)


def upsert_term(tenant: dict, term_id: str, start_date: str, end_date: str) -> bool:
    """Update start/end dates for an existing term. Returns True if found."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_terms SET start_date=?, end_date=? WHERE id=?",
        (start_date, end_date, term_id), db=db
    )
    # Check if any row was updated
    changed = db.execute(f"SELECT changes()").fetchone()[0]
    return changed > 0


def seed_default_terms(tenant: dict) -> None:
    """Insert four default 2026 terms if the terms table is empty."""
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    if db.execute(f"SELECT COUNT(*) FROM {p}_terms").fetchone()[0]:
        return  # already seeded
    defaults = [
        (f"{p}_term_winter",  'Winter 2026',  '2026-01-01', '2026-03-15'),
        (f"{p}_term_spring",  'Spring 2026',  '2026-03-16', '2026-06-30'),
        (f"{p}_term_summer",  'Summer 2026',  '2026-07-01', '2026-09-15'),
        (f"{p}_term_autumn",  'Autumn 2026',  '2026-09-16', '2026-12-31'),
    ]
    for tid, name, start, end in defaults:
        db.execute(
            f"INSERT OR IGNORE INTO {p}_terms (id, name, start_date, end_date) VALUES (?,?,?,?)",
            (tid, name, start, end)
        )
    db.commit()


# ---------------------------------------------------------------------------
# Classes / Schedule
# ---------------------------------------------------------------------------

def get_classes(tenant: dict, include_inactive: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_classes"
    sql += "" if include_inactive else " WHERE is_active = 1"
    sql += " ORDER BY schedule_day, schedule_time"
    return fetch_all(sql, db=db)


def get_class(tenant: dict, class_id: str) -> dict | None:
    p, db = _p(tenant), _db(tenant)
    return fetch_one(f"SELECT * FROM {p}_classes WHERE id = ?", (class_id,), db=db)


def create_class(tenant: dict, name: str, instructor: str = None,
                 schedule_day: str = None, schedule_time: str = None,
                 capacity: int = None) -> str:
    p, db = _p(tenant), _db(tenant)
    class_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_classes (id, name, instructor, schedule_day, schedule_time, capacity) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (class_id, name, instructor, schedule_day, schedule_time, capacity), db=db
    )
    return class_id


def update_class(tenant: dict, class_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {'name', 'title', 'instructor', 'instructor_id', 'schedule_day', 'schedule_time', 'capacity', 'is_active'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_classes SET {set_clause} WHERE id = ?",
        (*fields.values(), class_id), db=db
    )


def get_schedule_by_day(tenant: dict) -> dict[str, list]:
    classes = get_classes(tenant)
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    result = {d: [] for d in days}
    for c in classes:
        day = c.get('schedule_day')
        if day in result:
            result[day].append(c)
    return result


# ---------------------------------------------------------------------------
# Belt promotions (dojo archetype)
# ---------------------------------------------------------------------------

def get_belt_promotions(tenant: dict, limit: int = 20) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    try:
        return fetch_all(
            f"""SELECT bp.*, c.full_name AS member_name
                FROM {p}_belt_promotions bp
                JOIN {p}_clients c ON c.id = bp.client_id
                ORDER BY bp.promoted_at DESC LIMIT ?""",
            (limit,), db=db
        )
    except Exception:
        return []


def record_promotion(tenant: dict, client_id: str, to_belt: str,
                     to_belt_color: str = None, to_belt_border: str = None,
                     instructor: str = None, notes: str = None) -> str:
    p, db = _p(tenant), _db(tenant)
    last = fetch_one(
        f"SELECT to_belt FROM {p}_belt_promotions WHERE client_id = ? ORDER BY promoted_at DESC LIMIT 1",
        (client_id,), db=db
    )
    from_belt = last['to_belt'] if last else None
    promo_id = str(uuid.uuid4())
    execute(
        f"""INSERT INTO {p}_belt_promotions
            (id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (promo_id, client_id, from_belt, to_belt, to_belt_color, to_belt_border, instructor, notes),
        db=db
    )
    return promo_id


def get_belt_distribution(tenant: dict) -> dict[str, int]:
    p, db = _p(tenant), _db(tenant)
    try:
        rows = fetch_all(
            f"""SELECT to_belt, COUNT(*) as cnt
                FROM {p}_belt_promotions
                WHERE id IN (
                    SELECT MAX(id) FROM {p}_belt_promotions GROUP BY client_id
                )
                GROUP BY to_belt""",
            db=db
        )
        return {r['to_belt']: r['cnt'] for r in rows}
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Financial ledger
# ---------------------------------------------------------------------------

def get_ledger(tenant: dict, limit: int = 100) -> list[dict]:
    db = _db(tenant)
    tbl = _ledger_table(tenant)
    return fetch_all(
        f"SELECT * FROM {tbl} ORDER BY recorded_at DESC LIMIT ?",
        (limit,), db=db
    )


def create_ledger_entry(tenant: dict, entry_type: str, category: str,
                        amount: float, description: str = None,
                        client_id: str = None) -> str:
    db = _db(tenant)
    tbl = _ledger_table(tenant)
    entry_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {tbl} (id, entry_type, category, amount, description, client_id) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (entry_id, entry_type, category, amount, description, client_id), db=db
    )
    return entry_id


def get_financial_kpi(tenant: dict) -> dict:
    db = _db(tenant)
    tbl = _ledger_table(tenant)

    def _sum(where: str, params: tuple = ()) -> float:
        row = fetch_one(
            f"SELECT COALESCE(SUM(amount), 0) AS v FROM {tbl} WHERE {where}",
            params, db=db
        )
        return row['v'] if row else 0.0

    total_revenue = _sum("entry_type = 'revenue'")
    total_expenses = _sum("entry_type = 'expense'")
    mrr = _sum("entry_type = 'revenue' AND category = 'subscription'")
    by_category = {cat: _sum("category = ?", (cat,))
                   for cat in ('subscription', 'one_time', 'inventory', 'overhead')}

    return {
        'total_revenue': total_revenue,
        'total_expenses': total_expenses,
        'net': total_revenue - total_expenses,
        'mrr': mrr,
        'by_category': by_category,
    }


# ---------------------------------------------------------------------------
# Dashboard aggregates
# ---------------------------------------------------------------------------

def get_dashboard_stats(tenant: dict) -> dict:
    p, db = _p(tenant), _db(tenant)

    def _count(table_suffix: str, where: str = "1=1") -> int:
        row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_{table_suffix} WHERE {where}", db=db)
        return row['cnt'] if row else 0

    total_clients = _count('clients', 'is_active = 1')
    active_classes = _count('classes', 'is_active = 1')
    mrr = get_financial_kpi(tenant)['mrr']

    return {
        'total_students': total_clients,
        'active_members': total_clients,
        'active_classes': active_classes,
        'classes_this_week': active_classes,
        'mrr': mrr,
        'month_revenue': mrr,
        'promotions_ytd': _count('belt_promotions') if _table_exists(db, f'{_p(tenant)}_belt_promotions') else 0,
    }


def _table_exists(db, table_name: str) -> bool:
    row = fetch_one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,), db=db
    )
    return row is not None


# ---------------------------------------------------------------------------
# Shows & Show Types
# ---------------------------------------------------------------------------

def get_show_types(tenant: dict) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_show_types'):
        return []
    return fetch_all(f"SELECT * FROM {p}_show_types ORDER BY title", db=db)


def get_shows(tenant: dict, upcoming_only: bool = False) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_shows'):
        return []
    if upcoming_only:
        from datetime import date
        today = date.today().isoformat()
        return fetch_all(
            f"SELECT * FROM {p}_shows WHERE date >= ? OR date IS NULL ORDER BY date, time",
            (today,), db=db
        )
    return fetch_all(f"SELECT * FROM {p}_shows ORDER BY date DESC, time", db=db)


_DEFAULT_SHIFT_ROLES = ['Door', 'Bar', 'House Manager']


def create_show(tenant: dict, title: str, day: str = None, time: str = None,
                show_type_id: str = None, date: str = None, cost: str = None,
                capacity: int = 0, cast_ids: list = None) -> str:
    p, db = _p(tenant), _db(tenant)
    show_id = f"sh_{uuid.uuid4().hex[:8]}"
    execute(
        f"INSERT INTO {p}_shows (id, title, day, time, show_type_id, date, cost, capacity) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (show_id, title, day, time, show_type_id, date, cost, capacity or 0), db=db
    )
    if _table_exists(db, f'{p}_volunteer_shifts'):
        for role in _DEFAULT_SHIFT_ROLES:
            shift_id = f"vs_{uuid.uuid4().hex[:8]}"
            execute(
                f"INSERT INTO {p}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                (shift_id, show_id, role), db=db
            )
    if cast_ids and _table_exists(db, f'{p}_show_cast'):
        for performer_id in cast_ids:
            execute(
                f"INSERT OR IGNORE INTO {p}_show_cast (show_id, performer_id) VALUES (?, ?)",
                (show_id, performer_id), db=db
            )
    return show_id


def update_show(tenant: dict, show_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {'title', 'day', 'time', 'show_type_id', 'date', 'cost',
               'capacity', 'tickets_sold', 'revenue_override'}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_shows SET {set_clause} WHERE id = ?",
        (*fields.values(), show_id), db=db
    )


def delete_show(tenant: dict, show_id: str) -> None:
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts WHERE show_id = ?", (show_id,), db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast WHERE show_id = ?", (show_id,), db=db)
    execute(f"DELETE FROM {p}_shows WHERE id = ?", (show_id,), db=db)


def delete_all_shows(tenant: dict) -> int:
    p, db = _p(tenant), _db(tenant)
    if _table_exists(db, f'{p}_volunteer_shifts'):
        execute(f"DELETE FROM {p}_volunteer_shifts", db=db)
    if _table_exists(db, f'{p}_show_cast'):
        execute(f"DELETE FROM {p}_show_cast", db=db)
    row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_shows", db=db)
    count = row['cnt'] if row else 0
    execute(f"DELETE FROM {p}_shows", db=db)
    return count


# ---------------------------------------------------------------------------
# Volunteer Shifts
# ---------------------------------------------------------------------------

def get_shifts(tenant: dict) -> list[dict]:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return []
    return fetch_all(f"SELECT * FROM {p}_volunteer_shifts ORDER BY show_id, id", db=db)


def assign_shift(tenant: dict, shift_id: str, student_id: str | None) -> bool:
    p, db = _p(tenant), _db(tenant)
    if not _table_exists(db, f'{p}_volunteer_shifts'):
        return False
    shift = fetch_one(f"SELECT * FROM {p}_volunteer_shifts WHERE id = ?", (shift_id,), db=db)
    if not shift:
        return False
    execute(
        f"UPDATE {p}_volunteer_shifts SET student_id = ? WHERE id = ?",
        (student_id, shift_id), db=db
    )
    return True


# ---------------------------------------------------------------------------
# Clients — extended bigyes fields
# ---------------------------------------------------------------------------

def get_clients_as_users(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return by_clients rows shaped like the bigyes 'users' list admin.html expects."""
    p, db = _p(tenant), _db(tenant)
    sql = f"SELECT * FROM {p}_clients"
    sql += "" if include_inactive else " WHERE is_active = 1"
    sql += " ORDER BY full_name"
    rows = fetch_all(sql, db=db)

    enrollments_by_client: dict[str, list] = {}
    if _table_exists(db, f'{p}_enrollments') and _table_exists(db, f'{p}_classes'):
        for row in fetch_all(
            f"SELECT e.client_id, c.id AS class_id, c.name AS class_name "
            f"FROM {p}_enrollments e JOIN {p}_classes c ON c.id = e.class_id",
            db=db
        ):
            enrollments_by_client.setdefault(row['client_id'], []).append(
                {'id': row['class_id'], 'title': row['class_name']}
            )

    palette = [
        ['#FBBF24', '#F472B6'], ['#818CF8', '#FBBF24'],
        ['#34D399', '#FBBF24'], ['#FB7185', '#FBBF24'],
        ['#60A5FA', '#FBBF24'], ['#A78BFA', '#FBBF24'],
    ]
    users = []
    for i, row in enumerate(rows):
        full_name = row.get('full_name') or ''
        parts = full_name.split()
        initials = (
            (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2
            else (full_name[:2].upper() if full_name else '??')
        )
        identity = row.get('identity') or 'student'
        role_type = row.get('role_type') or 'Patron'
        if identity == 'stage_manager':
            level, team = 'SM', 'Admin'
        elif identity == 'teacher':
            level, team = 'INST', 'Teacher'
        else:
            level, team = 'L1', 'Student'

        users.append({
            'id':                       row['id'],
            'name':                     full_name,
            'full_name':                full_name,
            'email':                    row.get('email') or '',
            'identity':                 identity,
            'role_type':                role_type,
            'level':                    level,
            'team':                     team,
            'status':                   'Active' if row.get('is_active', 1) else 'Inactive',
            'is_active':                bool(row.get('is_active', 1)),
            'is_volunteer':             bool(row.get('is_volunteer', 0)),
            'points':                   row.get('points') or 0,
            'yes_and_points':           row.get('points') or 0,
            'bio':                      row.get('bio') or '',
            'can_view_finances':        bool(row.get('can_view_finances', 0)),
            'must_change_password':     bool(row.get('must_change_password', 0)),
            'password_change_requested': bool(row.get('password_change_requested', 0)),
            'initials':                 initials,
            'tint':                     palette[i % len(palette)],
            'enrolled_classes':         enrollments_by_client.get(row['id'], []),
            'lastShow':                 '—',
            'avatar':                   '',
            'joined_at':                row.get('created_at') or '',
        })
    return users


def update_client_extended(tenant: dict, client_id: str, **fields) -> None:
    p, db = _p(tenant), _db(tenant)
    allowed = {
        'full_name', 'email', 'phone', 'notes', 'is_active',
        'identity', 'role_type', 'is_volunteer', 'points', 'bio',
        'can_view_finances', 'must_change_password', 'password_change_requested',
        'payment_status', 'next_payment_due', 'sessions_purchased', 'monthly_fee',
    }
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_clients SET {set_clause} WHERE id = ?",
        (*fields.values(), client_id), db=db
    )


# ---------------------------------------------------------------------------
# Member Payments (gym archetype)
# ---------------------------------------------------------------------------

def _payment_table_exists(tenant: dict) -> bool:
    return _table_exists(_db(tenant), f'{_p(tenant)}_member_payments')


def get_member_payments(tenant: dict, month: int = None, year: int = None,
                        date_from: str = None, date_to: str = None,
                        client_id: str = None, status: str = None) -> list[dict]:
    """Return payment records with optional date and member filters."""
    p, db = _p(tenant), _db(tenant)
    if not _payment_table_exists(tenant):
        return []

    sql = (
        f"SELECT mp.*, c.full_name AS member_name, c.email AS member_email "
        f"FROM {p}_member_payments mp "
        f"LEFT JOIN {p}_clients c ON c.id = mp.client_id WHERE 1=1"
    )
    params: list = []

    if month and year:
        sql += " AND mp.period_month = ? AND mp.period_year = ?"
        params += [month, year]
    elif month:
        sql += " AND mp.period_month = ?"
        params.append(month)
    elif year:
        sql += " AND mp.period_year = ?"
        params.append(year)

    if date_from:
        sql += " AND mp.payment_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND mp.payment_date <= ?"
        params.append(date_to)
    if client_id:
        sql += " AND mp.client_id = ?"
        params.append(client_id)
    if status:
        sql += " AND mp.status = ?"
        params.append(status)

    sql += " ORDER BY mp.payment_date DESC"
    return fetch_all(sql, tuple(params), db=db)


def create_member_payment(tenant: dict, client_id: str, amount: float,
                          sessions_purchased: int = 0, payment_method: str = 'cash',
                          notes: str = None, period_month: int = None,
                          period_year: int = None, status: str = 'paid') -> str:
    """Record a payment and sync the member's session count and payment_status."""
    import uuid as _uuid
    from datetime import date as _date
    p, db = _p(tenant), _db(tenant)

    if not _payment_table_exists(tenant):
        return ''

    payment_id = str(_uuid.uuid4())
    today = _date.today().isoformat()
    pm = period_month or _date.today().month
    py = period_year or _date.today().year

    execute(
        f"INSERT INTO {p}_member_payments "
        f"(id, client_id, amount, sessions_purchased, payment_date, payment_method, notes, status, period_month, period_year) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (payment_id, client_id, amount, sessions_purchased, today, payment_method, notes, status, pm, py),
        db=db
    )

    if sessions_purchased > 0:
        execute(
            f"UPDATE {p}_clients SET sessions_purchased = COALESCE(sessions_purchased,0) + ?, "
            f"payment_status = 'paid' WHERE id = ?",
            (sessions_purchased, client_id), db=db
        )
    return payment_id


def mark_payment_status(tenant: dict, payment_id: str, status: str) -> bool:
    """Flip the status of a single payment record."""
    p, db = _p(tenant), _db(tenant)
    if status not in ('paid', 'pending', 'overdue') or not _payment_table_exists(tenant):
        return False
    execute(
        f"UPDATE {p}_member_payments SET status = ? WHERE id = ?",
        (status, payment_id), db=db
    )
    return True


def mark_member_payment_status(tenant: dict, client_id: str, payment_status: str) -> None:
    """Update the payment_status flag on a member client record."""
    p, db = _p(tenant), _db(tenant)
    if payment_status not in ('paid', 'pending', 'overdue'):
        return
    execute(
        f"UPDATE {p}_clients SET payment_status = ? WHERE id = ?",
        (payment_status, client_id), db=db
    )


def get_payment_summary_kpi(tenant: dict, month: int = None, year: int = None) -> dict:
    """Return KPI dict: paid/overdue/pending member counts and collected amounts."""
    p, db = _p(tenant), _db(tenant)

    members = fetch_all(
        f"SELECT id, full_name, email, payment_status, next_payment_due, monthly_fee, "
        f"sessions_purchased, points, is_active FROM {p}_clients "
        f"WHERE identity = 'student' AND is_active = 1",
        db=db
    )
    total_members = len(members)
    paid_count = sum(1 for m in members if m['payment_status'] == 'paid')
    overdue_count = sum(1 for m in members if m['payment_status'] == 'overdue')
    pending_count = sum(1 for m in members if m['payment_status'] in ('pending', None, ''))

    if not _payment_table_exists(tenant):
        return {
            'total_members': total_members, 'paid': paid_count,
            'overdue': overdue_count, 'pending': pending_count,
            'amount_collected': 0.0, 'amount_outstanding': 0.0,
        }

    sql = f"SELECT COALESCE(SUM(amount),0) AS v FROM {p}_member_payments WHERE status = 'paid'"
    params: list = []
    if month and year:
        sql += " AND period_month = ? AND period_year = ?"
        params += [month, year]
    row = fetch_one(sql, tuple(params), db=db)
    amount_collected = row['v'] if row else 0.0
    outstanding = sum((m['monthly_fee'] or 0) for m in members if m['payment_status'] in ('overdue', 'pending'))

    return {
        'total_members': total_members,
        'paid': paid_count,
        'overdue': overdue_count,
        'pending': pending_count,
        'amount_collected': amount_collected,
        'amount_outstanding': outstanding,
    }


def get_clients_with_payment_info(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return members enriched with trainer name, last payment date and sessions remaining."""
    p, db = _p(tenant), _db(tenant)
    sql = (
        f"SELECT c.*, t.full_name AS trainer_name "
        f"FROM {p}_clients c "
        f"LEFT JOIN {p}_clients t ON t.id = c.trainer_id "
        f"WHERE c.identity = 'student'"
    )
    if not include_inactive:
        sql += " AND c.is_active = 1"
    sql += " ORDER BY c.full_name"
    members = fetch_all(sql, db=db)

    latest_map: dict[str, str] = {}
    if _payment_table_exists(tenant):
        rows = fetch_all(
            f"SELECT client_id, MAX(payment_date) AS last_paid "
            f"FROM {p}_member_payments WHERE status='paid' GROUP BY client_id",
            db=db
        )
        latest_map = {r['client_id']: r['last_paid'] for r in rows}

    att_map: dict[str, int] = {}
    for row in fetch_all(f"SELECT client_id, COUNT(*) AS cnt FROM {p}_attendance GROUP BY client_id", db=db):
        att_map[row['client_id']] = row['cnt']

    result = []
    for m in members:
        mid = m['id']
        sessions_purchased = m.get('sessions_purchased') or 0
        sessions_used = att_map.get(mid, m.get('points') or 0)
        sessions_remaining = max(0, sessions_purchased - sessions_used)
        result.append({
            **dict(m),
            'trainer_name': m.get('trainer_name') or '—',
            'last_payment_date': latest_map.get(mid) or '—',
            'sessions_used': sessions_used,
            'sessions_remaining': sessions_remaining,
        })
    return result


# ---------------------------------------------------------------------------
# Weekly Calendar (gym — dashboard)
# ---------------------------------------------------------------------------

def get_weekly_calendar(tenant: dict) -> list[dict]:
    """
    Return 7-element list of day dicts for the dashboard calendar.
    Each dict: short, full, iso, date_label, is_today, classes.
    """
    from datetime import date as _date, timedelta as _td
    today = _date.today()
    monday = today - _td(days=today.weekday())

    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    short_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    all_classes = get_classes(tenant)
    class_by_day: dict[str, list] = {d: [] for d in day_names}
    for c in all_classes:
        day = c.get('schedule_day') or ''
        if day in class_by_day:
            class_by_day[day].append(c)

    week_days = []
    for i, (full, short) in enumerate(zip(day_names, short_names)):
        iso = (monday + _td(days=i)).isoformat()
        week_days.append({
            'full': full,
            'short': short,
            'iso': iso,
            'date_label': (monday + _td(days=i)).strftime('%-d %b'),
            'is_today': iso == today.isoformat(),
            'classes': class_by_day[full],
        })
    return week_days


# ---------------------------------------------------------------------------
# Enhanced attendance helpers
# ---------------------------------------------------------------------------

def get_attendance_for_class(tenant: dict, class_id: str, limit: int = 50) -> list[dict]:
    """Return attendance records for a specific class."""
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
    """Return check-in counts: today, this week, this month, all time."""
    from datetime import date as _date, timedelta as _td
    p, db = _p(tenant), _db(tenant)
    today = _date.today()
    week_start = (today - _td(days=today.weekday())).isoformat()
    month_start = today.replace(day=1).isoformat()
    today_str = today.isoformat()

    def _count(where: str, params: tuple = ()) -> int:
        row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_attendance WHERE {where}", params, db=db)
        return row['cnt'] if row else 0

    return {
        'today': _count("DATE(checked_in_at) = ?", (today_str,)),
        'this_week': _count("DATE(checked_in_at) >= ?", (week_start,)),
        'this_month': _count("DATE(checked_in_at) >= ?", (month_start,)),
        'total': _count("1=1"),
    }


def get_enrolled_members_for_class(tenant: dict, class_id: str) -> list[dict]:
    """Return active members enrolled in a specific class."""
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


# ---------------------------------------------------------------------------
# Inbox / Messaging
# ---------------------------------------------------------------------------

def _ensure_inbox_schema(tenant: dict) -> None:
    """Create the by_inbox table if it doesn't exist yet."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox (
            id           TEXT PRIMARY KEY,
            sender_email TEXT NOT NULL,
            sender_name  TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            subject      TEXT NOT NULL,
            body         TEXT NOT NULL DEFAULT '',
            is_read      INTEGER NOT NULL DEFAULT 0,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Replies table (threaded messages)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox_replies (
            id           TEXT PRIMARY KEY,
            message_id   TEXT NOT NULL REFERENCES {p}_inbox(id),
            sender_email TEXT NOT NULL,
            sender_name  TEXT NOT NULL,
            body         TEXT NOT NULL,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


def send_inbox_message(tenant: dict, sender_email: str, sender_name: str,
                       recipient_email: str, subject: str, body: str) -> str:
    """Insert a message into the recipient's inbox. Returns the new message id."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    msg_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox (id, sender_email, sender_name, recipient_email, subject, body) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (msg_id, sender_email, sender_name, recipient_email, subject, body), db=db
    )
    return msg_id


def get_inbox_messages(tenant: dict, recipient_email: str) -> list[dict]:
    """Return all inbox messages for a recipient, newest first, with replies."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    msgs = fetch_all(
        f"SELECT * FROM {p}_inbox WHERE recipient_email = ? ORDER BY created_at DESC",
        (recipient_email,), db=db
    )
    result = []
    for m in msgs:
        replies = fetch_all(
            f"SELECT * FROM {p}_inbox_replies WHERE message_id = ? ORDER BY created_at",
            (m['id'],), db=db
        )
        d = dict(m)
        d['replies'] = [dict(r) for r in replies]
        result.append(d)
    return result


def get_inbox_unread_count(tenant: dict, recipient_email: str) -> int:
    """Return the number of unread messages for a recipient."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_inbox WHERE recipient_email = ? AND is_read = 0",
        (recipient_email,), db=db
    )
    return row['cnt'] if row else 0


def mark_inbox_message_read(tenant: dict, message_id: str) -> None:
    """Mark a single message as read."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_inbox SET is_read = 1 WHERE id = ?",
        (message_id,), db=db
    )


def add_inbox_reply(tenant: dict, message_id: str,
                    sender_email: str, sender_name: str, body: str) -> str:
    """Append a reply to an inbox thread. Returns the new reply id."""
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    reply_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox_replies (id, message_id, sender_email, sender_name, body) "
        f"VALUES (?, ?, ?, ?, ?)",
        (reply_id, message_id, sender_email, sender_name, body), db=db
    )
    return reply_id

