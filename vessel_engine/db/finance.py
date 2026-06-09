# ── Finance Domain ───────────────────────────────────────────────────────────
"""Ledger, member payments, expenses, KPIs, and reporting aggregates.

Covers: Wealth Tapestry ledger CRUD, member payment lifecycle, expense
tracking, dashboard stats, payment summary KPIs, and the full reporting
KPI aggregator (business / retention / expansion dimensions).
"""
import uuid
from datetime import date as _date, timedelta as _td

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import (
    _db, _p, _table_exists, _ledger_table,
)


# ── Ledger (Wealth Tapestry) ─────────────────────────────────────────────────

def get_ledger(tenant: dict, limit: int = 100) -> list[dict]:
    """Return ledger entries ordered by recorded_at DESC.

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of ledger row dicts.
    """
    db = _db(tenant)
    tbl = _ledger_table(tenant)
    return fetch_all(
        f"SELECT * FROM {tbl} ORDER BY recorded_at DESC LIMIT ?",
        (limit,), db=db
    )


def create_ledger_entry(tenant: dict, entry_type: str, category: str,
                        amount: float, description: str = None,
                        client_id: str = None) -> str:
    """Insert a ledger entry and return the generated UUID.

    Args:
        tenant:      Vessel tenant dict.
        entry_type:  'revenue' or 'expense'.
        category:    Category string (e.g. 'subscription', 'overhead').
        amount:      Monetary amount.
        description: Optional free-text description.
        client_id:   Optional linked client UUID.
    Returns:
        UUID string of the created row.
    """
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
    """Return top-level financial KPIs from the ledger.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict with keys: total_revenue, total_expenses, net, mrr, by_category.
    """
    db = _db(tenant)
    tbl = _ledger_table(tenant)

    def _sum(where: str, params: tuple = ()) -> float:
        row = fetch_one(
            f"SELECT COALESCE(SUM(amount), 0) AS v FROM {tbl} WHERE {where}",
            params, db=db
        )
        return row['v'] if row else 0.0

    total_revenue  = _sum("entry_type = 'revenue'")
    total_expenses = _sum("entry_type = 'expense'")
    mrr            = _sum("entry_type = 'revenue' AND category = 'subscription'")
    by_category    = {cat: _sum("category = ?", (cat,))
                      for cat in ('subscription', 'one_time', 'inventory', 'overhead')}

    return {
        'total_revenue':  total_revenue,
        'total_expenses': total_expenses,
        'net':            total_revenue - total_expenses,
        'mrr':            mrr,
        'by_category':    by_category,
    }


def get_dashboard_stats(tenant: dict) -> dict:
    """Return aggregate counts and MRR for the vessel dashboard.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict with keys: total_students, active_members, active_classes,
        classes_this_week, mrr, month_revenue, promotions_ytd.
    """
    p, db = _p(tenant), _db(tenant)

    def _count(table_suffix: str, where: str = "1=1") -> int:
        row = fetch_one(f"SELECT COUNT(*) AS cnt FROM {p}_{table_suffix} WHERE {where}", db=db)
        return row['cnt'] if row else 0

    total_clients  = _count('clients', 'is_active = 1')
    active_classes = _count('classes', 'is_active = 1')
    mrr            = get_financial_kpi(tenant)['mrr']

    return {
        'total_students':    total_clients,
        'active_members':    total_clients,
        'active_classes':    active_classes,
        'classes_this_week': active_classes,
        'mrr':               mrr,
        'month_revenue':     mrr,
        'promotions_ytd':    (
            _count('belt_promotions')
            if _table_exists(db, f'{p}_belt_promotions') else 0
        ),
    }


# ── Member Payments ───────────────────────────────────────────────────────────

def _payment_table_exists(tenant: dict) -> bool:
    """Return True if the member_payments table exists for this vessel."""
    return _table_exists(_db(tenant), f'{_p(tenant)}_member_payments')


def get_member_payments(tenant: dict, month: int = None, year: int = None,
                        date_from: str = None, date_to: str = None,
                        client_id: str = None, status: str = None) -> list[dict]:
    """Return payment records with optional date, member, and status filters.

    Args:
        tenant:    Vessel tenant dict.
        month:     Filter by period_month (1–12).
        year:      Filter by period_year.
        date_from: ISO date lower bound on payment_date.
        date_to:   ISO date upper bound on payment_date.
        client_id: Filter to a single member UUID.
        status:    Filter by payment status string.
    Returns:
        List of payment row dicts joined with member name/email;
        empty list if payment table absent.
    """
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
    """Record a payment and sync the member's session count and payment_status.

    Args:
        tenant:             Vessel tenant dict.
        client_id:          UUID of the paying member.
        amount:             Payment amount.
        sessions_purchased: Number of sessions bought; increments client total.
        payment_method:     Payment method string (default 'cash').
        notes:              Optional free-text notes.
        period_month:       Billing month (defaults to current month).
        period_year:        Billing year (defaults to current year).
        status:             Payment status (default 'paid').
    Returns:
        UUID of the created payment row, or '' if the payment table is absent.
    """
    p, db = _p(tenant), _db(tenant)
    if not _payment_table_exists(tenant):
        return ''

    payment_id = str(uuid.uuid4())
    today      = _date.today().isoformat()
    pm         = period_month or _date.today().month
    py         = period_year  or _date.today().year

    execute(
        f"INSERT INTO {p}_member_payments "
        f"(id, client_id, amount, sessions_purchased, payment_date, payment_method, "
        f"notes, status, period_month, period_year) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (payment_id, client_id, amount, sessions_purchased, today,
         payment_method, notes, status, pm, py),
        db=db
    )
    if sessions_purchased > 0:
        execute(
            f"UPDATE {p}_clients SET sessions_purchased = COALESCE(sessions_purchased, 0) + ?, "
            f"payment_status = 'paid' WHERE id = ?",
            (sessions_purchased, client_id), db=db
        )
    return payment_id


def mark_payment_status(tenant: dict, payment_id: str, status: str) -> bool:
    """Flip the status of a single payment record.

    Args:
        tenant:     Vessel tenant dict.
        payment_id: UUID of the payment row.
        status:     Target status — must be 'paid', 'pending', or 'overdue'.
    Returns:
        True if updated; False if status invalid or table absent.
    """
    p, db = _p(tenant), _db(tenant)
    if status not in ('paid', 'pending', 'overdue') or not _payment_table_exists(tenant):
        return False
    execute(
        f"UPDATE {p}_member_payments SET status = ? WHERE id = ?",
        (status, payment_id), db=db
    )
    return True


def mark_member_payment_status(tenant: dict, client_id: str, payment_status: str) -> None:
    """Update the payment_status flag on a member's client record.

    Args:
        tenant:         Vessel tenant dict.
        client_id:      UUID of the target member.
        payment_status: New status — must be 'paid', 'pending', or 'overdue'.
    """
    p, db = _p(tenant), _db(tenant)
    if payment_status not in ('paid', 'pending', 'overdue'):
        return
    execute(
        f"UPDATE {p}_clients SET payment_status = ? WHERE id = ?",
        (payment_status, client_id), db=db
    )


def get_payment_summary_kpi(tenant: dict, month: int = None, year: int = None) -> dict:
    """Return KPI dict: member payment-status counts and collected/outstanding amounts.

    Args:
        tenant: Vessel tenant dict.
        month:  Optional billing month filter (1–12).
        year:   Optional billing year filter.
    Returns:
        Dict with keys: total_members, paid, overdue, pending,
        amount_collected, amount_outstanding.
    """
    p, db = _p(tenant), _db(tenant)
    members = fetch_all(
        f"SELECT id, full_name, email, payment_status, next_payment_due, monthly_fee, "
        f"sessions_purchased, points, is_active FROM {p}_clients "
        f"WHERE identity = 'student' AND is_active = 1",
        db=db
    )
    total_members  = len(members)
    paid_count     = sum(1 for m in members if m['payment_status'] == 'paid')
    overdue_count  = sum(1 for m in members if m['payment_status'] == 'overdue')
    pending_count  = sum(1 for m in members if m['payment_status'] in ('pending', None, ''))

    if not _payment_table_exists(tenant):
        return {
            'total_members': total_members, 'paid': paid_count,
            'overdue': overdue_count, 'pending': pending_count,
            'amount_collected': 0.0, 'amount_outstanding': 0.0,
        }

    sql    = f"SELECT COALESCE(SUM(amount), 0) AS v FROM {p}_member_payments WHERE status = 'paid'"
    params: list = []
    if month and year:
        sql += " AND period_month = ? AND period_year = ?"
        params += [month, year]
    row = fetch_one(sql, tuple(params), db=db)
    amount_collected  = row['v'] if row else 0.0
    amount_outstanding = sum(
        (m['monthly_fee'] or 0) for m in members
        if m['payment_status'] in ('overdue', 'pending')
    )

    return {
        'total_members':      total_members,
        'paid':               paid_count,
        'overdue':            overdue_count,
        'pending':            pending_count,
        'amount_collected':   amount_collected,
        'amount_outstanding': amount_outstanding,
    }


def get_clients_with_payment_info(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return student members enriched with trainer name, last payment date, and sessions remaining.

    Args:
        tenant:           Vessel tenant dict.
        include_inactive: Include inactive members when True.
    Returns:
        List of member dicts with extra keys: trainer_name, last_payment_date,
        sessions_used, sessions_remaining.
    """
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
            f"FROM {p}_member_payments WHERE status = 'paid' GROUP BY client_id",
            db=db
        )
        latest_map = {r['client_id']: r['last_paid'] for r in rows}

    att_map: dict[str, int] = {}
    for row in fetch_all(
        f"SELECT client_id, COUNT(*) AS cnt FROM {p}_attendance GROUP BY client_id", db=db
    ):
        att_map[row['client_id']] = row['cnt']

    result = []
    for m in members:
        mid                = m['id']
        sessions_purchased = m.get('sessions_purchased') or 0
        sessions_used      = att_map.get(mid, m.get('points') or 0)
        sessions_remaining = max(0, sessions_purchased - sessions_used)
        result.append({
            **dict(m),
            'trainer_name':       m.get('trainer_name') or '—',
            'last_payment_date':  latest_map.get(mid) or '—',
            'sessions_used':      sessions_used,
            'sessions_remaining': sessions_remaining,
        })
    return result


# ── Expenses ──────────────────────────────────────────────────────────────────

def get_expenses(tenant: dict, include_one_time: bool = True,
                 recurring_only: bool = False) -> list[dict]:
    """Return expense ledger rows, optionally filtered to recurring entries.

    Args:
        tenant:          Vessel tenant dict.
        include_one_time: Include one-time expenses when True (default).
        recurring_only:  Return only is_recurring=1 rows when True.
    Returns:
        List of expense row dicts ordered by recorded_at DESC.
    """
    db  = _db(tenant)
    tbl = _ledger_table(tenant)
    sql = f"SELECT * FROM {tbl} WHERE entry_type = 'expense'"
    if recurring_only:
        sql += " AND is_recurring = 1"
    elif not include_one_time:
        sql += " AND is_recurring = 0"
    sql += " ORDER BY recorded_at DESC"
    return fetch_all(sql, db=db)


def create_expense(tenant: dict, category: str, amount: float,
                   description: str = None, is_recurring: bool = False,
                   recurring_interval: str = None, next_recurrence: str = None,
                   expense_category: str = None) -> str:
    """Insert an expense row with optional recurring schedule metadata.

    Args:
        tenant:             Vessel tenant dict.
        category:           Ledger category string.
        amount:             Expense amount.
        description:        Optional description.
        is_recurring:       Mark as a recurring expense when True.
        recurring_interval: 'weekly', 'monthly', 'quarterly', or 'yearly'.
        next_recurrence:    ISO date of next expected charge.
        expense_category:   UI grouping category (e.g. 'rent', 'software').
    Returns:
        UUID of the created expense row.
    """
    db  = _db(tenant)
    tbl = _ledger_table(tenant)
    eid = str(uuid.uuid4())
    execute(
        f"INSERT INTO {tbl} "
        f"(id, entry_type, category, amount, description, "
        f"is_recurring, recurring_interval, next_recurrence, expense_category) "
        f"VALUES (?, 'expense', ?, ?, ?, ?, ?, ?, ?)",
        (eid, category, amount, description,
         1 if is_recurring else 0,
         recurring_interval, next_recurrence, expense_category),
        db=db
    )
    return eid


def get_recurring_expenses_summary(tenant: dict) -> list[dict]:
    """Return active recurring expenses with computed annual cost.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of dicts with keys: description, amount, recurring_interval,
        next_recurrence, expense_category, last_recorded, annual_cost.
    """
    db  = _db(tenant)
    tbl = _ledger_table(tenant)
    rows = fetch_all(
        f"SELECT description, amount, recurring_interval, next_recurrence, expense_category, "
        f"MAX(recorded_at) AS last_recorded "
        f"FROM {tbl} WHERE entry_type='expense' AND is_recurring=1 "
        f"GROUP BY description, recurring_interval ORDER BY amount DESC",
        db=db
    )
    multipliers = {'weekly': 52, 'monthly': 12, 'quarterly': 4, 'yearly': 1}
    result = []
    for r in rows:
        m = multipliers.get(r['recurring_interval'] or 'monthly', 12)
        result.append({**dict(r), 'annual_cost': round(r['amount'] * m, 2)})
    return result


# ── Reporting KPI Aggregator ──────────────────────────────────────────────────

def get_reporting_kpi(tenant: dict) -> dict:  # LONG: KPI aggregator — business/retention/expansion subqueries
    """Build the full reporting KPI dict for the vessel reporting dashboard.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        Dict with three sub-dicts:
        business   — revenue, expenses, margins, MoM growth, recurring costs, 6-month trend
        retention  — member counts, churn, at-risk list, tenure, LTV
        expansion  — class fill rates, trainer load, growth signals
    """
    p, db  = _p(tenant), _db(tenant)
    tbl    = _ledger_table(tenant)
    today  = _date.today()

    # ── date sentinels ───────────────────────────────────────────────
    month_start      = today.replace(day=1).isoformat()
    prev_month_end   = today.replace(day=1) - _td(days=1)
    prev_month_start = prev_month_end.replace(day=1).isoformat()
    year_start       = today.replace(month=1, day=1).isoformat()
    d30              = (today - _td(days=30)).isoformat()
    d90              = (today - _td(days=90)).isoformat()  # was missing in db_helpers — NameError fix

    # ── inner helpers ────────────────────────────────────────────────
    def _sum(where: str, params: tuple = ()) -> float:
        r = fetch_one(
            f"SELECT COALESCE(SUM(amount), 0) AS v FROM {tbl} WHERE {where}",
            params, db=db
        )
        return round(r['v'] if r else 0.0, 2)

    def _cnt(table_sfx: str, where: str = '1=1', params: tuple = ()) -> int:
        r = fetch_one(
            f"SELECT COUNT(*) AS c FROM {p}_{table_sfx} WHERE {where}",
            params, db=db
        )
        return r['c'] if r else 0

    # ── BUSINESS KPIs ────────────────────────────────────────────────
    rev_month  = _sum("entry_type='revenue' AND DATE(recorded_at) >= ?", (month_start,))
    rev_prev   = _sum("entry_type='revenue' AND DATE(recorded_at) BETWEEN ? AND ?",
                      (prev_month_start, prev_month_end.isoformat()))
    rev_ytd    = _sum("entry_type='revenue' AND DATE(recorded_at) >= ?", (year_start,))
    exp_month  = _sum("entry_type='expense' AND DATE(recorded_at) >= ?", (month_start,))
    exp_prev   = _sum("entry_type='expense' AND DATE(recorded_at) BETWEEN ? AND ?",
                      (prev_month_start, prev_month_end.isoformat()))
    exp_ytd    = _sum("entry_type='expense' AND DATE(recorded_at) >= ?", (year_start,))
    net_month  = round(rev_month - exp_month, 2)
    net_ytd    = round(rev_ytd - exp_ytd, 2)
    margin_pct = round((net_month / rev_month * 100) if rev_month else 0, 1)
    mom_growth = round(((rev_month - rev_prev) / rev_prev * 100) if rev_prev else 0, 1)
    mrr        = _sum("entry_type='revenue' AND category='subscription' AND DATE(recorded_at) >= ?",
                      (month_start,))

    rec_rows = fetch_all(
        f"SELECT recurring_interval, amount, expense_category, description "
        f"FROM {tbl} WHERE entry_type='expense' AND is_recurring=1 "
        f"GROUP BY description, recurring_interval",
        db=db
    )
    _mul = {'weekly': 4.33, 'monthly': 1, 'quarterly': 0.333, 'yearly': 0.0833}
    recurring_monthly_total = round(
        sum(r['amount'] * _mul.get(r['recurring_interval'] or 'monthly', 1) for r in rec_rows), 2
    )
    by_exp_category: dict[str, float] = {}
    for r in rec_rows:
        cat = r['expense_category'] or 'other'
        by_exp_category[cat] = round(
            by_exp_category.get(cat, 0)
            + r['amount'] * _mul.get(r['recurring_interval'] or 'monthly', 1), 2
        )

    # 6-month revenue & expense trend
    trend = []
    for i in range(5, -1, -1):
        m_date = today.replace(day=1)
        for _ in range(i):
            m_date = (m_date - _td(days=1)).replace(day=1)
        m_start  = m_date.isoformat()
        m_end_dt = (m_date.replace(day=28) + _td(days=4)).replace(day=1) - _td(days=1)
        m_end    = m_end_dt.isoformat()
        r_rev    = _sum("entry_type='revenue' AND DATE(recorded_at) BETWEEN ? AND ?", (m_start, m_end))
        r_exp    = _sum("entry_type='expense' AND DATE(recorded_at) BETWEEN ? AND ?", (m_start, m_end))
        trend.append({
            'month':       m_date.strftime('%b %Y'),
            'month_short': m_date.strftime('%b'),
            'revenue':     r_rev,
            'expenses':    r_exp,
            'net':         round(r_rev - r_exp, 2),
        })

    # ── RETENTION KPIs ───────────────────────────────────────────────
    active_members   = _cnt('clients', "identity='student' AND is_active=1")
    inactive_members = _cnt('clients', "identity='student' AND is_active=0")
    new_month        = _cnt('clients', "identity='student' AND DATE(created_at) >= ?", (month_start,))
    new_prev         = _cnt('clients', "identity='student' AND DATE(created_at) BETWEEN ? AND ?",
                            (prev_month_start, prev_month_end.isoformat()))

    at_risk_rows = fetch_all(
        f"SELECT c.id, c.full_name, c.email, c.next_payment_due, c.payment_status, "
        f"MAX(a.checked_in_at) AS last_seen "
        f"FROM {p}_clients c "
        f"LEFT JOIN {p}_attendance a ON a.client_id = c.id "
        f"WHERE c.identity='student' AND c.is_active=1 "
        f"GROUP BY c.id HAVING last_seen IS NULL OR DATE(last_seen) < ?",
        (d30,), db=db
    )
    at_risk_count = len(at_risk_rows)

    tenure_row = fetch_one(
        f"SELECT AVG(julianday('now') - julianday(created_at)) AS avg_t "
        f"FROM {p}_clients WHERE identity='student' AND is_active=1",
        db=db
    )
    avg_tenure_days = round(tenure_row['avg_t'] if tenure_row and tenure_row['avg_t'] else 0, 0)

    # Churn approximated from at-risk count (no deactivation-date column yet)
    churn_rate_30  = round((at_risk_count / active_members * 100) if active_members else 0, 1)
    retention_rate = round(100 - churn_rate_30, 1)

    att_30_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_attendance WHERE DATE(checked_in_at) >= ?",
        (d30,), db=db
    )
    att_30           = att_30_row['cnt'] if att_30_row else 0
    avg_sessions_30d = round(att_30 / active_members, 1) if active_members else 0

    ltv_row = (
        fetch_one(
            f"SELECT COALESCE(AVG(member_total), 0) AS ltv FROM ("
            f"  SELECT client_id, SUM(amount) AS member_total "
            f"  FROM {p}_member_payments WHERE status='paid' GROUP BY client_id"
            f")",
            db=db
        )
        if _table_exists(db, f'{p}_member_payments') else None
    )
    avg_ltv        = round(ltv_row['ltv'] if ltv_row else 0, 2)
    rev_per_member = round(rev_month / active_members, 2) if active_members else 0

    # ── EXPANSION KPIs ───────────────────────────────────────────────
    classes = fetch_all(
        f"SELECT c.id, c.name, c.capacity, c.instructor, c.schedule_day, "
        f"(SELECT COUNT(*) FROM {p}_enrollments e WHERE e.class_id=c.id) AS enrolled "
        f"FROM {p}_classes c WHERE c.is_active=1",
        db=db
    )
    total_capacity          = sum(c['capacity'] or 0 for c in classes)
    total_enrolled          = sum(c['enrolled'] for c in classes)
    avg_fill_rate           = round((total_enrolled / total_capacity * 100) if total_capacity else 0, 1)
    classes_near_capacity   = [c for c in classes if c['capacity'] and c['enrolled'] >= c['capacity'] * 0.8]
    classes_underutilized   = [c for c in classes if c['capacity'] and c['enrolled'] < c['capacity'] * 0.4]

    day_att = fetch_all(
        f"SELECT strftime('%w', checked_in_at) AS dow, COUNT(*) AS cnt "
        f"FROM {p}_attendance WHERE DATE(checked_in_at) >= ? "
        f"GROUP BY dow ORDER BY cnt DESC LIMIT 1",
        (d90,), db=db
    )
    day_names_map = {
        '0': 'Sunday', '1': 'Monday', '2': 'Tuesday', '3': 'Wednesday',
        '4': 'Thursday', '5': 'Friday', '6': 'Saturday',
    }
    busiest_day = day_names_map.get(day_att[0]['dow'], '—') if day_att else '—'

    trainer_load = fetch_all(
        f"SELECT t.full_name AS trainer, COUNT(m.id) AS members "
        f"FROM {p}_clients t "
        f"LEFT JOIN {p}_clients m ON m.trainer_id=t.id AND m.identity='student' AND m.is_active=1 "
        f"WHERE t.identity='trainer' AND t.is_active=1 "
        f"GROUP BY t.id ORDER BY members DESC",
        db=db
    )
    avg_members_per_trainer = round(
        sum(r['members'] for r in trainer_load) / len(trainer_load) if trainer_load else 0, 1
    )
    member_growth_mom = round(((new_month - new_prev) / new_prev * 100) if new_prev else 0, 1)

    return {
        'business': {
            'mrr':                     mrr,
            'rev_month':               rev_month,
            'rev_prev':                rev_prev,
            'rev_ytd':                 rev_ytd,
            'exp_month':               exp_month,
            'exp_prev':                exp_prev,
            'exp_ytd':                 exp_ytd,
            'net_month':               net_month,
            'net_ytd':                 net_ytd,
            'margin_pct':              margin_pct,
            'mom_growth':              mom_growth,
            'recurring_monthly_total': recurring_monthly_total,
            'by_expense_category':     by_exp_category,
            'trend':                   trend,
            'recurring_expenses':      rec_rows,
        },
        'retention': {
            'active_members':    active_members,
            'inactive_members':  inactive_members,
            'new_month':         new_month,
            'new_prev_month':    new_prev,
            'at_risk':           at_risk_rows[:8],
            'at_risk_count':     at_risk_count,
            'churn_rate_30':     churn_rate_30,
            'retention_rate':    retention_rate,
            'avg_tenure_days':   int(avg_tenure_days),
            'avg_sessions_30d':  avg_sessions_30d,
            'avg_ltv':           avg_ltv,
            'rev_per_member':    rev_per_member,
            'member_growth_mom': member_growth_mom,
        },
        'expansion': {
            'total_capacity':          total_capacity,
            'total_enrolled':          total_enrolled,
            'avg_fill_rate':           avg_fill_rate,
            'classes':                 [dict(c) for c in classes],
            'classes_near_capacity':   [dict(c) for c in classes_near_capacity],
            'classes_underutilized':   [dict(c) for c in classes_underutilized],
            'busiest_day':             busiest_day,
            'trainer_load':            [dict(r) for r in trainer_load],
            'avg_members_per_trainer': avg_members_per_trainer,
        },
    }
