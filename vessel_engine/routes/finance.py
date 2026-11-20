"""vessel_engine/routes/finance.py — Financial and reporting routes.

Covers:
  - /financials                        — ledger + KPI overview
  - /financials/new                    — add ledger entry
  - /financials/payment/new            — record member payment (gym)
  - /financials/payment/<id>/mark      — toggle payment status
  - /financials/member/<id>/mark       — quick-mark member paid/overdue
  - /reporting                         — KPI reporting dashboard (gym)
  - /reporting/expense/new             — add cost entry
  - /backstage/reports                 — BigYes reports page
  - /backstage/finances                — BigYes finance summary
  - /api/financials/message-unpaid     — bulk payment reminder
  - /api/reports/seasonal-trends       — seasonal enrollment/revenue trends
  - /api/reports/show-efficiency       — show efficiency metrics
  - /api/reports/top-spenders          — top-spender list
  - /api/reports/volunteer-metrics     — volunteer participation
"""

from flask import current_app, g, jsonify, redirect, request, url_for

from vessel_engine.auth import require_finance_access, require_vessel_auth
from vessel_engine.db import (
    create_expense,
    create_ledger_entry,
    create_member_payment,
    get_classes,
    get_clients_as_users,
    get_clients_with_payment_info,
    get_financial_kpi,
    get_ledger,
    get_member_payments,
    get_payment_summary_kpi,
    get_recurring_expenses_summary,
    get_reporting_kpi,
    get_shifts,
    mark_member_payment_status,
    mark_payment_status,
    update_client_extended,
)
from vessel_engine.modules import feature_enabled
from vessel_engine.modules.shows.db import get_shows
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp


# ---------------------------------------------------------------------------
# Financials (owner + finance-access gated)
# ---------------------------------------------------------------------------

def _parse_fee(raw) -> float:
    """Parse a free-text class fee ("¥12,000", "€40", "$25.50") into a float.

    Currency-agnostic: drops everything except digits and the decimal point, so a
    yen fee no longer reads as 0 (the old parser only stripped the euro sign).
    Comma is treated as a thousands separator; a European decimal comma ("12,50")
    would be misread — fees are entered by the vessel, so keep that convention.
    Returns 0.0 for blank/unparseable input.
    """
    import re
    cleaned = re.sub(r'[^0-9.]', '', str(raw or ''))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


@vessel_bp.route('/financials')
@require_finance_access
def financials():
    """Render the financials ledger with KPI cards and optional date filters.

    Query params:
        month (int), year (int)  — filter member payments to this period.
        date_from, date_to       — ISO date range filter.
        tab (str)                — active tab on the financials page.
    """
    from datetime import date as _date

    filter_month     = request.args.get('month', type=int) or None
    filter_year      = request.args.get('year', type=int) or None
    filter_date_from = request.args.get('date_from', '').strip() or None
    filter_date_to   = request.args.get('date_to', '').strip() or None
    active_tab       = request.args.get('tab', 'overview')

    ledger = get_ledger(g.tenant, limit=200)
    kpi    = get_financial_kpi(g.tenant)

    archetype             = g.tenant.get('elemental_affinity', '')
    pay_kpi               = {}
    member_payments       = []
    members_with_payments = []
    if archetype == 'gym':
        pay_kpi = get_payment_summary_kpi(
            g.tenant, month=filter_month, year=filter_year
        )
        member_payments = get_member_payments(
            g.tenant,
            month=filter_month, year=filter_year,
            date_from=filter_date_from, date_to=filter_date_to,
        )
        members_with_payments = get_clients_with_payment_info(
            g.tenant, include_inactive=False
        )

    today = _date.today()
    return render_vessel_template(
        'financials.html',
        ledger=ledger, kpi=kpi, pay_kpi=pay_kpi,
        member_payments=member_payments,
        members_with_payments=members_with_payments,
        filter_month=filter_month, filter_year=filter_year,
        filter_date_from=filter_date_from, filter_date_to=filter_date_to,
        active_tab=active_tab,
        current_month=today.month, current_year=today.year,
        active_page='financials',
    )


@vessel_bp.route('/financials/new', methods=['GET', 'POST'])
@require_finance_access
def financial_new():
    """Add a new ledger entry (revenue or expense)."""
    from flask import flash
    from datetime import date as _date

    if request.method == 'POST':
        entry_type  = request.form.get('entry_type', '').strip()
        category    = request.form.get('category', '').strip()
        amount_str  = request.form.get('amount', '').strip()
        description = request.form.get('description', '').strip() or None

        if entry_type not in ('revenue', 'expense'):
            flash('Invalid entry type.', 'error')
        elif category not in ('subscription', 'one_time', 'inventory', 'overhead'):
            flash('Invalid category.', 'error')
        else:
            try:
                amount = float(amount_str)
                if amount <= 0:
                    raise ValueError
                create_ledger_entry(g.tenant, entry_type, category, amount, description)
                label = 'Revenue' if entry_type == 'revenue' else 'Expense'
                flash(f'{label} of ${amount:.2f} recorded.', 'success')
            except (ValueError, TypeError):
                flash('Invalid amount.', 'error')
        return redirect(url_for('vessel.financials'))

    today                 = _date.today()
    ledger                = get_ledger(g.tenant, limit=200)
    kpi                   = get_financial_kpi(g.tenant)
    archetype             = g.tenant.get('elemental_affinity', '')
    pay_kpi               = get_payment_summary_kpi(g.tenant) if archetype == 'gym' else {}
    members_with_payments = get_clients_with_payment_info(g.tenant) if archetype == 'gym' else []
    return render_vessel_template(
        'financials.html',
        ledger=ledger, kpi=kpi, pay_kpi=pay_kpi,
        member_payments=[], members_with_payments=members_with_payments,
        filter_month=None, filter_year=None, filter_date_from=None, filter_date_to=None,
        active_tab='overview', current_month=today.month, current_year=today.year,
        active_page='financials', form_mode='new',
    )


@vessel_bp.route('/financials/payment/new', methods=['POST'])
@require_finance_access
def payment_new():
    """Record a member payment (gym archetype).

    Form fields: client_id, amount, sessions_purchased, payment_method,
                 notes, period_month, period_year, next_payment_due.
    """
    from flask import flash

    client_id    = request.form.get('client_id', '').strip()
    amount_str   = request.form.get('amount', '0').strip()
    sessions_str = request.form.get('sessions_purchased', '0').strip()
    method       = request.form.get('payment_method', 'cash').strip()
    notes        = request.form.get('notes', '').strip() or None
    period_month = request.form.get('period_month', type=int) or None
    period_year  = request.form.get('period_year', type=int) or None
    next_due     = request.form.get('next_payment_due', '').strip() or None

    if not client_id:
        flash('Member is required.', 'error')
        return redirect(url_for('vessel.financials', tab='payments'))
    try:
        amount   = float(amount_str)
        sessions = int(sessions_str) if sessions_str else 0
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash('Invalid amount.', 'error')
        return redirect(url_for('vessel.financials', tab='payments'))

    create_member_payment(
        g.tenant, client_id, amount,
        sessions_purchased=sessions, payment_method=method,
        notes=notes, period_month=period_month, period_year=period_year,
        status='paid',
    )
    if next_due:
        update_client_extended(g.tenant, client_id, next_payment_due=next_due, payment_status='paid')
    else:
        update_client_extended(g.tenant, client_id, payment_status='paid')

    flash('Payment recorded.', 'success')
    return redirect(url_for('vessel.financials', tab='payments'))


@vessel_bp.route('/financials/payment/<payment_id>/mark', methods=['POST'])
@require_finance_access
def payment_mark(payment_id):
    """Toggle a payment record status (paid / overdue)."""
    status = request.form.get('status', 'paid').strip()
    mark_payment_status(g.tenant, payment_id, status)
    return redirect(url_for('vessel.financials', tab='payments'))


@vessel_bp.route('/financials/member/<client_id>/mark', methods=['POST'])
@require_finance_access
def member_mark_payment(client_id):
    """Quick-mark a member as paid / overdue from the payment tracker."""
    status = request.form.get('status', 'paid').strip()
    mark_member_payment_status(g.tenant, client_id, status)
    return redirect(url_for('vessel.financials', tab='payments'))


# ---------------------------------------------------------------------------
# Reporting dashboard (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/reporting')
@require_finance_access
def reporting():
    """Full KPI reporting dashboard: business health, retention, expansion."""
    kpi       = get_reporting_kpi(g.tenant)
    recurring = get_recurring_expenses_summary(g.tenant)
    return render_vessel_template(
        'reporting.html', kpi=kpi, recurring=recurring, active_page='reporting',
    )


@vessel_bp.route('/reporting/expense/new', methods=['POST'])
@require_finance_access
def reporting_expense_new():
    """Add a cost entry (one-time or recurring) from the reporting page."""
    from flask import flash

    description  = request.form.get('description', '').strip() or None
    category     = request.form.get('category', 'overhead').strip()
    exp_category = request.form.get('expense_category', 'other').strip()
    amount_str   = request.form.get('amount', '0').strip()
    is_recurring = bool(request.form.get('is_recurring'))
    rec_interval = request.form.get('recurring_interval', 'monthly').strip() or None
    next_rec     = request.form.get('next_recurrence', '').strip() or None

    if category not in ('subscription', 'one_time', 'inventory', 'overhead'):
        category = 'overhead'
    try:
        amount = float(amount_str)
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash('Invalid amount.', 'error')
        return redirect(url_for('vessel.reporting'))

    create_expense(
        g.tenant, category=category, amount=amount, description=description,
        is_recurring=is_recurring,
        recurring_interval=rec_interval if is_recurring else None,
        next_recurrence=next_rec if is_recurring else None,
        expense_category=exp_category,
    )
    label = 'Recurring' if is_recurring else 'One-time'
    flash(f'{label} cost of €{amount:.2f} recorded.', 'success')
    return redirect(url_for('vessel.reporting'))


# ---------------------------------------------------------------------------
# BigYes backstage pages
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/reports')
@require_vessel_auth
def backstage_reports():
    """Render the BigYes reports page."""
    return render_vessel_template('reports.html', active_page='reports')


def _nd_classes(tenant):
    """Class/roster/session data for the ND payment flow; never lets a data problem break the page."""
    try:
        from datetime import date
        from vessel_engine.db.finance_nd import nd_classes
        return nd_classes(tenant, date.today().isoformat())
    except Exception:
        return []


@vessel_bp.route('/backstage/finances')
@require_finance_access
def backstage_finances():
    """Render the BigYes finances summary with class and show balances."""
    ledger = get_ledger(g.tenant)
    kpi    = get_financial_kpi(g.tenant)

    filter_date_from = request.args.get('date_from', '')
    filter_date_to   = request.args.get('date_to', '')

    # The ledger table only holds manual entries made via the separate
    # /financials/new form — it is not where BigYes's real class/show
    # revenue lives, so it alone cannot drive the summary cards. Those
    # come from the same enrollment/fee- and ticket-derived numbers used
    # for the class_balances/show_balances detail tables below, plus
    # whatever manual ledger entries exist, so the two reconcile instead
    # of showing independent (and inconsistent) totals.
    ledger_revenue  = sum(e['amount'] for e in ledger if e['entry_type'] == 'revenue')
    total_expenses  = sum(e['amount'] for e in ledger if e['entry_type'] == 'expense')

    # Build enrollment count per class for revenue estimation
    all_users_fin  = get_clients_as_users(g.tenant)
    enroll_map_fin: dict = {}
    for u in all_users_fin:
        for ec in u.get('enrolled_classes', []):
            enroll_map_fin[ec['id']] = enroll_map_fin.get(ec['id'], 0) + 1

    class_balances = []
    for c in get_classes(g.tenant):
        enrolled = enroll_map_fin.get(c['id'], 0)
        fee_val  = _parse_fee(c.get('fee'))
        gross = fee_val * enrolled
        class_balances.append({
            'id':          c['id'],
            'title':       c['name'],
            'enrolled':    enrolled,
            'per_student': fee_val,
            'gross':       gross,
            'fees':        0.0,
            'net':         gross,
        })

    show_balances = []
    for s in (get_shows(g.tenant) if feature_enabled(g.tenant, 'shows') else []):
        tickets    = s.get('tickets_sold') or 0
        gross      = float(s.get('revenue_override') or 0)
        cost_str   = s.get('cost') or ''
        try:
            ticket_price = float(cost_str.replace('€', '').replace(',', '').strip())
        except (ValueError, AttributeError):
            ticket_price = 0.0
        show_balances.append({
            'id':           s['id'],
            'title':        s['title'],
            'date':         s.get('date') or '',
            'tickets':      tickets,
            'ticket_price': ticket_price,
            'gross':        gross if gross else ticket_price * tickets,
            'fees':         0.0,
            'net':          gross if gross else ticket_price * tickets,
        })

    # Real payments (who paid what, per session): collected vs expected, student balances, churn.
    pay_ledger, student_rows, churn = [], [], {"students": [], "by_class": []}
    collected_total = 0.0
    class_expenses_total = 0.0
    try:
        from vessel_engine.db import class_payments as _cp
        collected = _cp.collected_by_class(g.tenant)
        class_exp = _cp.expenses_by_class(g.tenant)
        for cb in class_balances:
            cb['collected'] = collected.get(cb['id'], 0.0)
            cb['fees'] = class_exp.get(cb['id'], 0.0)          # class expenses (admin-entered per session)
            cb['net'] = cb['collected'] - cb['fees']
        collected_total = sum(collected.values())
        class_expenses_total = sum(class_exp.values())
        pay_ledger = _cp.ledger(g.tenant, 100)
        bal = _cp.balances(g.tenant)
        _names = {u['id']: u.get('name') or u.get('full_name') for u in all_users_fin}
        student_rows = sorted(({'id': k, 'name': _names.get(k) or '—', **v} for k, v in bal.items()),
                              key=lambda r: -r['balance'])
        churn = _cp.churn_risk(g.tenant)
    except Exception:
        for cb in class_balances:
            cb.setdefault('collected', 0.0)

    classes_gross = collected_total      # real money in (payments or manual session takings), not the fee x enrolled estimate
    total_expenses += class_expenses_total
    shows_gross   = sum(s['gross'] for s in show_balances)
    total_gross   = ledger_revenue + classes_gross + shows_gross

    # Per-session view (owner, 2026-11-20: fees are paid per session, not per class). Additive context only:
    # templates that ignore it (BigYes) are untouched. Period defaults to the current calendar month.
    import calendar
    from datetime import date as _d
    _today = _d.today()
    _iso = lambda v: v if (v and len(v) == 10 and v[4] == '-' and v[7] == '-') else ''
    period_from = _iso(filter_date_from) or _today.replace(day=1).isoformat()
    period_to   = _iso(filter_date_to) or _today.replace(day=calendar.monthrange(_today.year, _today.month)[1]).isoformat()
    class_sessions, period_gross, period_expenses = [], 0.0, 0.0
    try:
        from vessel_engine.db import class_payments as _cp2
        class_sessions = _cp2.sessions_summary(g.tenant, period_from, period_to)
        in_period = [e for e in ledger if period_from <= str(e.get('recorded_at') or '')[:10] <= period_to]
        period_gross = (sum(e['amount'] for e in in_period if e['entry_type'] == 'revenue')
                        + sum(c['collected'] for c in class_sessions))
        period_expenses = (sum(e['amount'] for e in in_period if e['entry_type'] == 'expense')
                           + sum(c['expenses'] for c in class_sessions))
    except Exception:
        current_app.logger.exception('finances: per-session summary failed')

    return render_vessel_template(
        'finances.html',
        ledger=ledger, kpi=kpi,
        class_sessions=class_sessions, period_from=period_from, period_to=period_to,
        period_gross=period_gross, period_expenses=period_expenses,
        period_net=period_gross - period_expenses,
        total_gross=total_gross, total_expenses=total_expenses,
        net_balance=total_gross - total_expenses,
        class_balances=class_balances, show_balances=show_balances,
        pay_ledger=pay_ledger, student_rows=student_rows, churn=churn, collected_total=collected_total,
        nd_classes=_nd_classes(g.tenant),
        filter_date_from=filter_date_from, filter_date_to=filter_date_to,
        active_page='backstage_finances',
    )


# ---------------------------------------------------------------------------
# API — Payment reminder
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/financials/message-unpaid', methods=['POST'])
@require_finance_access
def api_message_unpaid():
    """Send a payment reminder to all members with overdue/pending status.

    Expects JSON: {message (str, optional body override)}.

    2026-10-29: routed through email_service.send_payment_reminder_email()
    instead of calling resend.Emails.send() directly — the old code bypassed
    the per-vessel Runes key (always used the platform env var) and hardcoded
    "noreply@rayfitness.com" as the sender regardless of which vessel this
    ran on. It also swallowed every exception (including unrelated ones from
    get_clients_with_payment_info above) into a fake 'ok: True, sent: 0'
    response. Per-member send failures are now counted individually instead.

    Returns:
        JSON {ok, sent, targets}.
    """
    from shared_backend.services.email_service import send_payment_reminder_email
    from shared_backend.services.tenant_service import get_tenant_config

    data    = request.get_json(silent=True) or {}
    body    = (data.get('message') or '').strip()
    members = get_clients_with_payment_info(g.tenant, include_inactive=False)
    targets = [m for m in members if m.get('payment_status') in ('overdue', 'pending')]

    try:
        vessel_config = get_tenant_config(g.tenant)
    except Exception:
        vessel_config = None

    tenant_name = g.tenant.get('name', 'Your School')
    sent = 0
    for m in targets:
        if not m.get('email'):
            continue
        if send_payment_reminder_email(
            to_email=m['email'],
            full_name=m.get('full_name', ''),
            tenant_name=tenant_name,
            message_body=body,
            vessel_config=vessel_config,
        ):
            sent += 1

    return jsonify({'ok': True, 'sent': sent, 'targets': len(targets)})


# ---------------------------------------------------------------------------
# API — Reports
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/reports/seasonal-trends', methods=['GET'])
@require_vessel_auth
def api_reports_seasonal_trends():
    """Return seasonal enrollment/revenue trends for reports.html."""
    return jsonify({
        "ok":                       True,
        "monthly_attendance":       [],
        "monthly_show_utilization": [],
        "day_of_week_attendance":   {},
        "total_shows_analysed":     0,
        "total_attendance_records": 0,
    })


@vessel_bp.route('/api/reports/show-efficiency', methods=['GET'])
@require_vessel_auth
def api_reports_show_efficiency():
    """Return show efficiency metrics (fill rate, revenue) for reports.html."""
    shows = [
        {
            "id":           s["id"],
            "title":        s["title"],
            "date":         s.get("date") or "",
            "tickets_sold": s.get("tickets_sold") or 0,
            "capacity":     s.get("capacity") or 0,
            "revenue":      float(s.get("revenue_override") or 0),
            "fill_rate":    round(
                (s.get("tickets_sold") or 0) / max(s.get("capacity") or 1, 1) * 100, 1
            ),
        }
        for s in (get_shows(g.tenant) if feature_enabled(g.tenant, 'shows') else [])
    ]
    return jsonify({"ok": True, "shows": shows})


@vessel_bp.route('/api/reports/top-spenders', methods=['GET'])
@require_vessel_auth
def api_reports_top_spenders():
    """Return the top spenders by total revenue paid + points for reports.html."""
    from vessel_engine.db import _p, _db
    from database import fetch_all

    limit = min(int(request.args.get('limit', 50)), 999)
    p, db = _p(g.tenant), _db(g.tenant)
    try:
        rows = fetch_all(
            f"SELECT c.id, c.full_name AS name, c.email, c.points, "
            f"COALESCE((SELECT SUM(w.amount) FROM {p}_wealth_tapestry w "
            f"           WHERE w.client_id = c.id AND w.entry_type='revenue'), 0) AS total "
            f"FROM {p}_clients c WHERE c.is_active = 1 "
            f"ORDER BY total DESC, c.points DESC LIMIT ?",
            (limit,), db=db
        )
        students = [dict(r) for r in rows]
    except Exception:
        students = []
    return jsonify({"ok": True, "students": students})


@vessel_bp.route('/api/reports/volunteer-metrics', methods=['GET'])
@require_vessel_auth
def api_reports_volunteer_metrics():
    """Return volunteer participation metrics for reports.html."""
    from vessel_engine.db import get_clients_as_users as _gcau
    all_shifts  = get_shifts(g.tenant)
    all_users   = _gcau(g.tenant)
    vols        = [u for u in all_users if u.get('is_volunteer')]
    claimed     = sum(1 for s in all_shifts if s.get('student_id'))
    open_shifts = len(all_shifts) - claimed
    role_shortage = [{"role": "Open Shifts", "shortage": open_shifts}] if open_shifts > 0 else []

    # Per-volunteer claimed-shift counts. Previously hardcoded to 0 for every
    # volunteer regardless of real data, even though all_shifts (fetched just
    # above) already carries this — the reports.html "Volunteer Metrics" card
    # showed every volunteer as having claimed nothing no matter how many
    # shifts they'd actually signed up for.
    shifts_by_volunteer: dict = {}
    for s in all_shifts:
        sid = s.get('student_id')
        if sid:
            shifts_by_volunteer[sid] = shifts_by_volunteer.get(sid, 0) + 1

    return jsonify({
        "ok":                     True,
        "volunteers":             [
            {"id": u["id"], "name": u["name"], "shifts_claimed": shifts_by_volunteer.get(u["id"], 0)}
            for u in vols
        ],
        "role_shortage_analysis": role_shortage,
        "total_volunteers":       len(vols),
    })
