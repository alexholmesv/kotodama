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
    allowed = {'name', 'instructor', 'schedule_day', 'schedule_time', 'capacity', 'is_active'}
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
    }
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f"{k} = ?" for k in fields)
    execute(
        f"UPDATE {p}_clients SET {set_clause} WHERE id = ?",
        (*fields.values(), client_id), db=db
    )
