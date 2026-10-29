import json
import bcrypt
from shared_backend.utils.parsers import parse_bulk_upload_file
from flask import (
    Blueprint, request, session, redirect, url_for,
    g, flash, abort, Response, jsonify, current_app
)
from extensions import limiter
from database import fetch_one, fetch_all, revive_soft_deleted_person, get_platform_db
from shared_backend.auth.permissions import is_kamisama
from shared_backend.services.tenant_service import get_tenant_config
from vessel_engine.auth import require_vessel_auth, require_finance_access, require_owner_access
from vessel_engine.renderer import render_vessel_template
from vessel_engine.db import (
    get_clients, get_client, create_client, update_client,
    get_classes, get_class, create_class, update_class,
    get_schedule_by_day,
    get_ledger, create_ledger_entry, get_financial_kpi,
    get_dashboard_stats,
    get_belt_promotions, record_promotion, get_belt_distribution,
    get_shows, get_show_types,
    get_shifts, assign_shift,
    create_show, update_show, delete_show, delete_all_shows,
    get_clients_as_users, update_client_extended,
    get_trainers, create_trainer,
    record_attendance, get_attendance,
    # gym payment & calendar helpers
    get_member_payments, create_member_payment, mark_payment_status,
    mark_member_payment_status, get_payment_summary_kpi,
    get_clients_with_payment_info, get_weekly_calendar,
    get_attendance_for_class, get_attendance_stats, get_enrolled_members_for_class,
    # gym reporting & recurring expenses
    get_reporting_kpi, create_expense, get_recurring_expenses_summary,
    # inbox / messaging
    get_inbox_messages, get_inbox_unread_count,
    mark_inbox_message_read, add_inbox_reply, send_inbox_message,
    # term helpers
    get_terms, upsert_term, seed_default_terms,
    # bulk soft-delete + 24-hour undo window (members only)
    soft_delete_members_bulk,
    restore_bulk,
    revive_soft_deleted_client,
    # secondary IntegrityError rescue: purge soft-delete + overwrite attributes
    revive_and_overwrite_soft_deleted_client,
    # challenge system (bigyes)
    get_pending_challenges, get_all_challenges, post_challenge,
    accept_challenge, submit_challenge_response,
    get_challenge_responses, rate_challenge_response,
    resolve_challenge_winner, close_challenge, delete_challenge,
    # volunteer shift system (bigyes — request/accept flow)
    get_student_shifts, respond_shift,
    # trophy / achievement system (bigyes)
    get_student_trophies, get_all_trophies,
    _check_and_award_trophies,
    # student messaging helpers (bigyes)
    send_student_message, get_sent_messages, get_students_for_messaging,
    # activity audit log
    log_action, get_activity_log,
    # callboard transmission log
    save_callboard_log, get_callboard_logs, get_callboard_log_detail,
    get_inbox_activity,
    # external email log + templates
    get_email_logs, save_email_log,
    get_email_templates, upsert_email_template,
)

vessel_bp = Blueprint('vessel', __name__)


def _actor() -> tuple[str, str, str]:
    """Return (email, full_name, role) for the currently authenticated person.

    Safe to call inside any @require_vessel_auth route — g.current_person and
    g.current_identity are guaranteed to be set by the decorator.

    Returns:
        Tuple of (actor_email, actor_name, actor_role) strings. Empty strings
        on any unexpected missing state so log_action never raises.
    """
    p = getattr(g, 'current_person', None) or {}
    i = getattr(g, 'current_identity', None) or {}
    return (
        p.get('email', ''),
        p.get('full_name', ''),
        i.get('identity_type', ''),
    )


_STUDIO_SCHEDULE = [
    {"id": "ss001", "days": "Mon & Wed", "time": "7–9 PM",  "level": "L1",
     "title": "Foundations of Yes",     "room": "Annex Studio", "room_tag": "annex",
     "instructor": "—", "enrolled": 0, "capacity": 16},
    {"id": "ss002", "days": "Tue & Thu", "time": "7–9 PM",  "level": "L2",
     "title": "Game of the Scene",      "room": "Loring Stage", "room_tag": "loring",
     "instructor": "—", "enrolled": 0, "capacity": 14},
]

_BOX_OFFICE = {"cash_flow_24h": 0.0, "pipeline_total": 0.0, "overdue_invoices": 0, "shows": []}

_SUPERADMIN_EMAILS = {'admin@bigyes.com', 'ella@bigyes.com', 'kiva@bigyes.com'}


def _build_bigyes_context(tenant, **overrides) -> dict:
    """Build the full context dict that admin.html needs (mirrors bigyes _sm_context)."""
    from datetime import date as _date, timedelta as _td

    all_users = get_clients_as_users(tenant, include_inactive=True)
    all_classes = get_classes(tenant)
    all_shows = get_shows(tenant)
    all_shifts = get_shifts(tenant)
    all_show_types = get_show_types(tenant)

    # Hide ghost owner-client rows from non-superadmin viewers so owners can
    # assign themselves to classes / volunteer pools without leaking their
    # admin address into every roster.
    person = getattr(g, 'current_person', None)
    person_email = (person['email'] if person else '') or ''
    is_superadmin = person_email in _SUPERADMIN_EMAILS
    if not is_superadmin:
        all_users = [u for u in all_users if u['email'] not in _SUPERADMIN_EMAILS]

    today = _date.today()
    week_start = today - _td(days=today.weekday())
    week_end = week_start + _td(days=6)
    _day_idx = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
                "Friday": 4, "Saturday": 5, "Sunday": 6}

    week_days = [
        {
            "full":     (week_start + _td(days=i)).strftime("%A"),
            "short":    (week_start + _td(days=i)).strftime("%a"),
            "date":     (week_start + _td(days=i)).strftime("%-d %b"),
            "iso":      (week_start + _td(days=i)).isoformat(),
            "is_today": (week_start + _td(days=i)) == today,
        }
        for i in range(7)
    ]

    week_sessions = []
    for cls in all_classes:
        day = cls.get('schedule_day') or ''
        if day not in _day_idx:
            continue
        cls_day = week_start + _td(days=_day_idx[day])
        week_sessions.append({
            "day":      day[:3],
            "date":     cls_day.strftime("%-d %b"),
            "time":     cls.get('schedule_time') or '—',
            "title":    cls.get('name') or '',
            "count":    0,
            "is_today": cls_day == today,
        })

    roster = [
        {
            "id":                       u['id'],
            "name":                     u['name'],
            "level":                    u['level'],
            "team":                     u['team'],
            "status":                   u['status'],
            "lastShow":                 u['lastShow'],
            "points":                   u['points'],
            "initials":                 u['initials'],
            "tint":                     u['tint'],
            "is_volunteer":             u['is_volunteer'],
            "role_type":                u['role_type'],
            "email":                    u['email'],
            "bio":                      u['bio'],
            "enrolled_classes":         u['enrolled_classes'],
            "identity":                 u['identity'],
            "can_view_finances":        u['can_view_finances'],
            "is_active":                u['is_active'],
            "joined_at":                u['joined_at'],
            "must_change_password":     u['must_change_password'],
            "password_change_requested": u['password_change_requested'],
            "avatar":                   u['avatar'],
        }
        for u in all_users
    ]

    ctx = {
        "shows":                  all_shows,
        "shifts":                 all_shifts,
        "classes":                all_classes,
        "users":                  all_users,
        "performers":             all_users,
        "students":               all_users,
        "show_types":             all_show_types,
        "roster_json":            json.dumps(roster),
        "classes_json":           json.dumps([{**dict(c), 'title': c.get('name', '')} for c in all_classes]),
        "show_types_json":        json.dumps([{"id": st["id"], "title": st["title"]} for st in all_show_types]),
        "cast_performers_json":   json.dumps([
            {"id": u["id"], "name": u["name"]}
            for u in all_users
            if u.get("role_type") in {"Company_Player", "Mocatriz"}
        ]),
        "is_superadmin":          is_superadmin,
        "superadmin_email":       next(iter(_SUPERADMIN_EMAILS)),
        "box_office_json":        json.dumps(_BOX_OFFICE),
        "scene_library_json":     json.dumps([]),
        "studio_schedule_json":   json.dumps(_STUDIO_SCHEDULE),
        "custom_spont_pools_json": json.dumps([]),
        "terms":                  [],
        "terms_json":             json.dumps([]),
        "today_label":            today.strftime("%A %-d %B"),
        "week_days":              week_days,
        "week_sessions":          week_sessions,
        "student_count":          sum(1 for u in all_users if u['identity'] == 'student'),
        "teacher_count":          sum(1 for u in all_users if u['identity'] == 'teacher'),
        # Shows whose date falls within the current Mon–Sun ISO calendar week.
        # Used by the dashboard card to show only this week's shift coverage.
        "this_week_shows":        [
            s for s in all_shows
            if s.get('date') and week_start.isoformat() <= s['date'] <= week_end.isoformat()
        ],
        "week_start_iso":         week_start.isoformat(),
        "week_end_iso":           week_end.isoformat(),
    }
    ctx.update(overrides)
    return ctx


@vessel_bp.before_request
def require_active_vessel():
    if not getattr(g, 'tenant', None):
        abort(404)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@vessel_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("15 per minute")
def login():
    if (session.get('vessel_person_id')
            and session.get('vessel_slug') == g.tenant['vessel_slug']):
        return redirect(url_for('vessel.dashboard'))

    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        # LOWER() on both sides ensures a@B.com matches a@b.com — SQLite TEXT
        # comparisons are case-sensitive for non-ASCII without this normalisation.
        person = fetch_one(
            "SELECT * FROM persons "
            "WHERE LOWER(email) = LOWER(?) AND is_active = 1 AND role != 'kotodama_admin'",
            (email,)
        )
        if person and bcrypt.checkpw(password.encode(), person['password_hash'].encode()):
            if is_kamisama(person):
                error = 'Access denied.'
            else:
                identity = fetch_one(
                    "SELECT * FROM identities WHERE person_id = ? AND tenant_slug = ?",
                    (person['id'], g.tenant['vessel_slug'])
                )
                if identity:
                    session.clear()
                    session['vessel_person_id'] = person['id']
                    session['vessel_slug'] = g.tenant['vessel_slug']
                    # Log successful login
                    log_action(
                        g.tenant,
                        actor_email=person['email'],
                        actor_name=person.get('full_name'),
                        actor_role=identity.get('role'),
                        action='login',
                        detail='Successful login',
                        ip_address=request.remote_addr,
                    )
                    # If the member has a pending forced password change, bypass
                    # any ?next= redirect and go straight to dashboard where the
                    # forced-change modal will fire automatically.
                    from vessel_engine.db import _p, _db
                    client_row = fetch_one(
                        f"SELECT must_change_password FROM {_p(g.tenant)}_clients "
                        f"WHERE LOWER(email) = LOWER(?)",
                        (email,), db=_db(g.tenant)
                    )
                    if client_row and client_row.get('must_change_password'):
                        return redirect(url_for('vessel.dashboard'))
                    # Stage managers land directly on the performers roster
                    # rather than the dashboard to match their day-to-day workflow.
                    if identity.get('identity_type') == 'stage_manager':
                        next_url = request.args.get('next')
                        return redirect(
                            next_url if next_url and next_url.startswith('/') else url_for('vessel.performers')
                        )
                    next_url = request.args.get('next')
                    return redirect(
                        next_url if next_url and next_url.startswith('/') else url_for('vessel.dashboard')
                    )
                error = 'No access to this vessel.'
        else:
            error = 'Invalid credentials.'

    return render_vessel_template('login.html', error=error, active_page='login')


@vessel_bp.route('/logout')
def logout():
    session.pop('vessel_person_id', None)
    session.pop('vessel_slug', None)
    return redirect(url_for('vessel.login'))


# ---------------------------------------------------------------------------
# Forgot-password / reset-password flow
#
# Token design:
#   raw_token  = secrets.token_urlsafe(32)  — sent in the URL, never stored
#   stored_token = SHA-256(raw_token)        — stored in persons.reset_token
# This prevents a database read from revealing a usable token even if the DB
# is compromised, while keeping the verification O(1) (hash-and-compare).
# ---------------------------------------------------------------------------

_RESET_TOKEN_TTL_MINUTES = 30


@vessel_bp.route('/forgot-password', methods=['GET', 'POST'])
@limiter.limit("5 per minute")
def forgot_password():
    """Render the forgot-password form and dispatch the reset email on POST.

    POST body:
        email (str): The registered member email to send a reset link to.

    Always returns a generic success message regardless of whether the email
    exists — prevents user enumeration.

    Returns:
        GET  → forgot_password.html template
        POST → redirect to login with a success flash-like query param
    """
    import secrets
    import hashlib
    from datetime import datetime, timezone, timedelta
    from database import fetch_one, execute
    from shared_backend.services.email_service import send_password_reset_email
    from shared_backend.services.tenant_service import get_tenant_config

    sent = False
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        person = fetch_one(
            "SELECT id, full_name, email FROM persons "
            "WHERE LOWER(email) = ? AND is_active = 1 AND role != 'kotodama_admin'",
            (email,)
        )

        if person:
            # Verify this person actually belongs to the current vessel
            identity = fetch_one(
                "SELECT id FROM identities WHERE person_id = ? AND tenant_slug = ?",
                (person['id'], g.tenant['vessel_slug'])
            )
            if identity:
                raw_token = secrets.token_urlsafe(32)
                # Store only the hash — raw token travels in the email link only
                token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
                expiry = (
                    datetime.now(timezone.utc) + timedelta(minutes=_RESET_TOKEN_TTL_MINUTES)
                ).strftime('%Y-%m-%dT%H:%M:%SZ')

                execute(
                    "UPDATE persons SET reset_token = ?, reset_token_expiry = ? WHERE id = ?",
                    (token_hash, expiry, person['id'])
                )

                # Build the absolute reset URL for this vessel's host
                reset_url = (
                    f"{request.scheme}://{request.host}"
                    f"/reset-password/{raw_token}"
                )

                try:
                    vessel_config = get_tenant_config(g.tenant)
                except Exception:
                    vessel_config = None

                tenant_name = g.tenant.get('name', g.tenant.get('vessel_slug', 'Your School'))
                send_password_reset_email(
                    to_email=person['email'],
                    full_name=person['full_name'],
                    tenant_name=tenant_name,
                    reset_url=reset_url,
                    expiry_minutes=_RESET_TOKEN_TTL_MINUTES,
                    vessel_config=vessel_config,
                )

        # Generic response — never reveal whether the address was found
        sent = True

    return render_vessel_template('forgot_password.html', sent=sent, active_page='login')


@vessel_bp.route('/reset-password/<raw_token>', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
def reset_password(raw_token: str):
    """Validate the one-time token and update the member's passphrase.

    GET:  Render the reset form when the token is valid and unexpired.
    POST: Hash and persist the new password, then invalidate the token.

    Args:
        raw_token: The URL-safe token from the reset email link.

    POST body:
        password  (str): New passphrase (min 8 chars enforced server-side).
        password2 (str): Confirmation — must match password.

    Returns:
        GET  → reset_password.html (or error page on invalid/expired token)
        POST → redirect to /login on success; back to form on validation error
    """
    import hashlib
    from datetime import datetime, timezone
    from database import fetch_one, execute

    error = None
    success = False

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

    person = fetch_one(
        "SELECT id, full_name, email, reset_token, reset_token_expiry FROM persons "
        "WHERE reset_token = ? AND is_active = 1 AND role != 'kotodama_admin'",
        (token_hash,)
    )

    # Validate token existence and expiry before rendering or processing
    token_valid = False
    if person and person['reset_token_expiry']:
        expiry_dt = datetime.strptime(
            person['reset_token_expiry'], '%Y-%m-%dT%H:%M:%SZ'
        ).replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) < expiry_dt:
            token_valid = True

    if not token_valid:
        return render_vessel_template(
            'reset_password.html',
            error='This reset link is invalid or has expired. Please request a new one.',
            token_valid=False,
            success=False,
            active_page='login',
        )

    if request.method == 'POST':
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')

        if len(password) < 8:
            error = 'Password must be at least 8 characters.'
        elif password != password2:
            error = 'Passwords do not match.'
        else:
            new_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            # Flush new hash and clear the one-time token atomically
            execute(
                "UPDATE persons "
                "SET password_hash = ?, reset_token = NULL, reset_token_expiry = NULL "
                "WHERE id = ?",
                (new_hash, person['id'])
            )
            success = True
            return redirect(url_for('vessel.login') + '?reset=1')

    return render_vessel_template(
        'reset_password.html',
        error=error,
        token_valid=True,
        success=success,
        raw_token=raw_token,
        active_page='login',
    )


# ---------------------------------------------------------------------------
# Locale switcher — stores vessel_locale in session for allow_multilang vessels
# ---------------------------------------------------------------------------

@vessel_bp.route('/set-locale')
def set_locale():
    """Persist a locale choice in the session for multilingual vessels.

    Accepts:
        locale (str): BCP-47 locale code (e.g. 'en', 'es', 'ca', 'ja').
        next   (str): Relative path to redirect back to after switching.

    Only activates when the vessel's runes have allow_multilang=True;
    otherwise a no-op redirect keeps behaviour safe for monolingual vessels.
    """
    import re as _re
    locale = request.args.get('locale', '').strip().lower()
    # Validate against a safe BCP-47 pattern: ll, ll-RR, ll_RR, lll
    if _re.match(r'^[a-z]{2,3}([_-][a-zA-Z]{2,4})?$', locale):
        session['vessel_locale'] = locale
    # Only allow relative next-URLs to prevent open-redirect attacks
    next_url = request.args.get('next', '/')
    if not next_url.startswith('/'):
        next_url = '/'
    return redirect(next_url)


# ---------------------------------------------------------------------------
# Dashboard — multi-role aware
# ---------------------------------------------------------------------------

def _has_instance_template(template_name: str) -> bool:
    import os
    from flask import current_app
    slug = g.tenant.get('vessel_slug') or g.tenant.get('slug', '')
    instances_dir = current_app.config.get('INSTANCES_DIR', 'instances')
    path = os.path.join(current_app.root_path, instances_dir, slug, 'templates', template_name)
    return os.path.isfile(path)


@vessel_bp.route('/dashboard')
@require_vessel_auth
def dashboard():
    config = get_tenant_config(g.tenant)
    stats = get_dashboard_stats(g.tenant)
    clients = get_clients(g.tenant)
    classes = get_classes(g.tenant)

    # Vessels with a custom admin.html use it as their main dashboard
    if _has_instance_template('admin.html'):
        ctx = _build_bigyes_context(
            g.tenant,
            show_roster=False,
            show_section=None,
            active_page='dashboard',
        )
        ctx['shows'] = get_shows(g.tenant, upcoming_only=True)
        return render_vessel_template('admin.html', **ctx)

    belt_dist = get_belt_distribution(g.tenant)
    # Shape into list for dojodesk dashboard template
    belt_counts = [
        {'name': belt, 'count': cnt, 'color': '#c41e3a', 'border': 'rgba(196,30,58,.4)'}
        for belt, cnt in belt_dist.items()
    ]
    belt_total = sum(belt_dist.values())

    archetype = g.tenant.get('elemental_affinity', '')
    week_days = get_weekly_calendar(g.tenant) if archetype == 'gym' else []
    pay_kpi = get_payment_summary_kpi(g.tenant) if archetype == 'gym' else {}
    att_stats = get_attendance_stats(g.tenant) if archetype == 'gym' else {}

    return render_vessel_template(
        'dashboard.html',
        stats={**stats, **att_stats, **pay_kpi},
        recent_students=clients[:6],
        recent_members=clients[:6],
        upcoming_classes=classes[:5],
        my_classes=classes[:5],
        todays_classes=classes[:3],
        enrolled_classes=classes[:3],
        belt_counts=belt_counts,
        belt_total=belt_total,
        news_posts=[],
        week_days=week_days,
        active_page='dashboard',
    )


# ---------------------------------------------------------------------------
# Clients / Students / Members
# ---------------------------------------------------------------------------

@vessel_bp.route('/students')
@vessel_bp.route('/members')
@vessel_bp.route('/clients')
@require_vessel_auth
def clients():
    archetype = g.tenant['elemental_affinity']
    template = 'members.html' if archetype == 'dojo' else 'students.html'
    if archetype == 'gym':
        all_clients = get_clients_with_payment_info(g.tenant, include_inactive=True)
    else:
        all_clients = get_clients(g.tenant, include_inactive=True)
    trainers = get_trainers(g.tenant) if archetype == 'gym' else []
    return render_vessel_template(
        template, students=all_clients, members=all_clients, all_m=all_clients,
        trainers=trainers, active_page='students'
    )


@vessel_bp.route('/students/new', methods=['GET', 'POST'])
@vessel_bp.route('/members/new', methods=['GET', 'POST'])
@vessel_bp.route('/clients/new', methods=['GET', 'POST'])
@require_vessel_auth
def client_new():
    archetype = g.tenant['elemental_affinity']
    form_template = 'members.html' if archetype == 'dojo' else 'students.html'
    trainers = get_trainers(g.tenant) if archetype == 'gym' else []

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip() or None
        phone = request.form.get('phone', '').strip() or None
        notes = request.form.get('notes', '').strip() or None
        trainer_id = request.form.get('trainer_id', '').strip() or None

        if not full_name:
            flash('Name is required.', 'error')
        else:
            # Check for soft-deleted records and revive if found
            if email:
                revived_client_id = revive_soft_deleted_client(g.tenant, email)
                if revived_client_id:
                    # Update the revived record with new data
                    update_client(g.tenant, revived_client_id,
                                  full_name=full_name, phone=phone, notes=notes,
                                  trainer_id=trainer_id, is_active=1)
                    client_id = revived_client_id
                    # Also revive at platform level
                    revive_soft_deleted_person(email, get_platform_db())
                else:
                    # Create new client
                    client_id = create_client(g.tenant, full_name, email, phone, notes, trainer_id=trainer_id)
            else:
                client_id = create_client(g.tenant, full_name, email, phone, notes, trainer_id=trainer_id)

            if archetype == 'gym':
                monthly_fee = request.form.get('monthly_fee', '').strip() or None
                next_due = request.form.get('next_payment_due', '').strip() or None
                update_client_extended(g.tenant, client_id,
                                       monthly_fee=float(monthly_fee) if monthly_fee else 0,
                                       next_payment_due=next_due,
                                       payment_status='pending')
            flash(f'Member "{full_name}" enrolled.', 'success')
            return redirect(url_for('vessel.clients'))

    if archetype == 'gym':
        all_clients = get_clients_with_payment_info(g.tenant, include_inactive=True)
    else:
        all_clients = get_clients(g.tenant, include_inactive=True)
    return render_vessel_template(form_template, students=all_clients, members=all_clients, all_m=all_clients,
                                  trainers=trainers, active_page='students', form_mode='new')


@vessel_bp.route('/students/<client_id>', methods=['GET', 'POST'])
@vessel_bp.route('/members/<client_id>', methods=['GET', 'POST'])
@vessel_bp.route('/clients/<client_id>', methods=['GET', 'POST'])
@require_vessel_auth
def client_edit(client_id):
    archetype = g.tenant['elemental_affinity']
    template = 'members.html' if archetype == 'dojo' else 'students.html'
    client = get_client(g.tenant, client_id)
    if not client:
        abort(404)
    trainers = get_trainers(g.tenant) if archetype == 'gym' else []

    if request.method == 'POST':
        fields = {
            'full_name': request.form.get('full_name', '').strip(),
            'email': request.form.get('email', '').strip() or None,
            'phone': request.form.get('phone', '').strip() or None,
            'notes': request.form.get('notes', '').strip() or None,
            'trainer_id': request.form.get('trainer_id', '').strip() or None,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        elif 'reactivate' in request.form:
            fields['is_active'] = 1
        if archetype == 'gym':
            mf = request.form.get('monthly_fee', '').strip()
            nd = request.form.get('next_payment_due', '').strip() or None
            ps = request.form.get('payment_status', '').strip()
            if mf:
                fields['monthly_fee'] = float(mf)
            if nd:
                fields['next_payment_due'] = nd
            if ps in ('paid', 'pending', 'overdue'):
                fields['payment_status'] = ps
        if fields['full_name']:
            update_client(g.tenant, client_id, **{k: v for k, v in fields.items()
                                                   if k in {'full_name','email','phone','notes','trainer_id','is_active'}})
            update_client_extended(g.tenant, client_id, **{k: v for k, v in fields.items()
                                                            if k in {'monthly_fee','next_payment_due','payment_status','is_active'}})
            flash('Record updated.', 'success')
        return redirect(url_for('vessel.clients'))

    if archetype == 'gym':
        all_clients = get_clients_with_payment_info(g.tenant, include_inactive=True)
        member_payments = get_member_payments(g.tenant, client_id=client_id)
    else:
        all_clients = get_clients(g.tenant, include_inactive=True)
        member_payments = []

    return render_vessel_template(
        template, students=all_clients, members=all_clients, all_m=all_clients,
        trainers=trainers, active_page='students', form_mode='edit', editing=client,
        member_payments=member_payments,
    )


# ---------------------------------------------------------------------------
# Trainers (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/trainers')
@require_vessel_auth
def trainers():
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    return render_vessel_template('trainers.html', trainers=all_trainers, active_page='trainers')


@vessel_bp.route('/trainers/new', methods=['GET', 'POST'])
@require_vessel_auth
def trainer_new():
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        if not full_name:
            flash('Name is required.', 'error')
            return render_vessel_template('trainers.html', trainers=all_trainers,
                                          active_page='trainers', form_mode='new')
        create_trainer(
            g.tenant, full_name,
            email=request.form.get('email', '').strip() or None,
            phone=request.form.get('phone', '').strip() or None,
            bio=request.form.get('bio', '').strip() or None,
        )
        flash(f'Trainer "{full_name}" added.', 'success')
        return redirect(url_for('vessel.trainers'))
    return render_vessel_template('trainers.html', trainers=all_trainers,
                                  active_page='trainers', form_mode='new')


@vessel_bp.route('/trainers/<trainer_id>', methods=['GET', 'POST'])
@require_vessel_auth
def trainer_edit(trainer_id):
    trainer = get_client(g.tenant, trainer_id)
    if not trainer:
        abort(404)
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    if request.method == 'POST':
        fields = {
            'full_name': request.form.get('full_name', '').strip(),
            'email': request.form.get('email', '').strip() or None,
            'phone': request.form.get('phone', '').strip() or None,
            'bio': request.form.get('bio', '').strip() or None,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        if fields['full_name']:
            update_client(g.tenant, trainer_id, **fields)
            flash('Trainer updated.', 'success')
        return redirect(url_for('vessel.trainers'))
    return render_vessel_template('trainers.html', trainers=all_trainers,
                                  active_page='trainers', form_mode='edit', editing=trainer)


# ---------------------------------------------------------------------------
# Attendance (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/attendance', methods=['GET', 'POST'])
@require_vessel_auth
def attendance():
    all_members = get_clients(g.tenant, include_inactive=False)
    all_classes = get_classes(g.tenant)

    # Phase 7.4s -- a teacher may only take or view attendance for their OWN
    # classes and the students enrolled in them; stage managers/owners/
    # managers keep full tenant-wide access. Scoped here, before anything
    # below reads these lists, so a teacher can't reach another teacher's
    # roster by hand-editing ?class_id= or posting a client_id directly --
    # this is real server-side enforcement, not just hiding options in the
    # UI. Matching is by instructor name against the logged-in person's own
    # full_name (classes store "instructor" as free text, same as every
    # other place in this codebase that associates a class with a teacher --
    # there's no instructor_id column to join on instead).
    identity_type = (g.current_identity.get('identity_type') or '').strip().lower()
    allowed_member_ids = None  # None == no restriction (stage_manager/owner/manager)
    if identity_type == 'teacher':
        teacher_name = (g.current_person.get('full_name') or '').strip().lower()
        all_classes = [
            c for c in all_classes
            if (c.get('instructor') or '').strip().lower() == teacher_name
        ]
        teacher_class_ids = {c['id'] for c in all_classes}
        roster_for_scope = get_clients_as_users(g.tenant, include_inactive=False)
        allowed_member_ids = {
            u['id'] for u in roster_for_scope
            if any(ec.get('id') in teacher_class_ids for ec in (u.get('enrolled_classes') or []))
        }
        all_members = [m for m in all_members if m['id'] in allowed_member_ids]

    if request.method == 'POST':
        client_id = request.form.get('client_id', '').strip()
        class_id = request.form.get('class_id', '').strip() or None
        notes = request.form.get('notes', '').strip() or None

        # Bulk class check-in: comma-separated client IDs
        bulk_ids = request.form.get('bulk_client_ids', '').strip()
        if bulk_ids:
            ids = [x.strip() for x in bulk_ids.split(',') if x.strip()]
            if allowed_member_ids is not None:
                ids = [cid for cid in ids if cid in allowed_member_ids]
            for cid in ids:
                record_attendance(g.tenant, cid, class_id=class_id, notes=notes)
            flash(f'{len(ids)} check-in(s) recorded.', 'success')
        elif client_id:
            if allowed_member_ids is not None and client_id not in allowed_member_ids:
                flash('That member is not in one of your classes.', 'error')
                return redirect(url_for('vessel.attendance'))
            record_attendance(g.tenant, client_id, class_id=class_id, notes=notes)
            flash('Attendance recorded.', 'success')
        else:
            flash('Member is required.', 'error')
        return redirect(url_for('vessel.attendance'))

    # Class filter for focused per-class view -- ignore a class_id outside
    # this teacher's own scope rather than leaking that class's roster.
    selected_class_id = request.args.get('class_id', '').strip() or None
    if selected_class_id and allowed_member_ids is not None:
        if selected_class_id not in {c['id'] for c in all_classes}:
            selected_class_id = None

    logs = get_attendance(g.tenant, limit=200)
    if allowed_member_ids is not None:
        scoped_class_ids = {c['id'] for c in all_classes}
        logs = [
            r for r in logs
            if r.get('client_id') in allowed_member_ids
            or r.get('class_id') in scoped_class_ids
        ]
    att_stats = get_attendance_stats(g.tenant)

    # Per-class enrolled members (for quick check-in)
    enrolled_for_class = []
    if selected_class_id:
        enrolled_for_class = get_enrolled_members_for_class(g.tenant, selected_class_id)
        if allowed_member_ids is not None:
            enrolled_for_class = [m for m in enrolled_for_class if m['id'] in allowed_member_ids]
        class_logs = get_attendance_for_class(g.tenant, selected_class_id, limit=50)
    else:
        class_logs = []

    return render_vessel_template(
        'attendance.html', members=all_members,
        classes=all_classes, logs=logs, att_stats=att_stats,
        selected_class_id=selected_class_id,
        enrolled_for_class=enrolled_for_class,
        class_logs=class_logs,
        active_page='attendance'
    )


# ---------------------------------------------------------------------------
# Classes / Schedule
# ---------------------------------------------------------------------------

@vessel_bp.route('/classes')
@vessel_bp.route('/schedule')
@require_vessel_auth
def classes():
    """
    Render the Classes & Cohorts view with calendar, sessions, and term management.

    Supports both week view (default) and month view via ?view=month parameter.
    Navigation: ?week_start=YYYY-MM-DD or ?month_start=YYYY-MM-DD

    Context Variables:
      - classes, active_classes, future_classes, past_classes: class lists
      - view_mode: 'week' or 'month'
      - calendar_days: 7-day week list with sessions (week view)
      - month_weeks: 4-6 week grid for month view
      - week_label, month_label: formatted date range strings
      - Navigation dates: prev_week, next_week, prev_month_start, next_month_start, week_start_monday
      - terms: list of term objects with start/end dates
      - all_students_json, all_teachers_json: JSON blobs for enrollment UI
    """
    from datetime import date as _date, timedelta as _td, datetime as _dt

    archetype = g.tenant['elemental_affinity']
    template = 'schedule.html' if archetype == 'dojo' else 'classes.html'
    raw_classes = get_classes(g.tenant, include_inactive=True)
    schedule = get_schedule_by_day(g.tenant)

    # Build student/teacher JSON blobs for bigyes classes.html panel
    all_users = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ('student', 'teacher', 'stage_manager')]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']

    # Build enrollment map: class_id → list of enrolled users
    enroll_map: dict = {}
    for u in all_users:
        for ec in u.get('enrolled_classes', []):
            enroll_map.setdefault(ec['id'], []).append(u)

    # Shape classes for bigyes classes.html (needs title, enrolled_count, teacher_name, etc.)
    def _shape_class(c):
        enrolled = enroll_map.get(c['id'], [])
        instructor = c.get('instructor') or '—'
        teacher = next((t for t in all_teachers if t['name'] == instructor), None)
        day  = c.get('schedule_day') or ''
        time = c.get('schedule_time') or ''
        return {
            **c,
            'title':          c.get('name', ''),
            'schedule':       f"{day} {time}".strip(),
            'teacher_name':   instructor,
            'teacher_id':     teacher['id'] if teacher else '',
            'enrolled_count': len(enrolled),
            'students':       [{'id': u['id'], 'name': u['name'],
                                 'yes_and_points': u.get('points', 0),
                                 'role_type': u.get('role_type', 'Patron')} for u in enrolled],
            'fee':            c.get('fee') or '',
        }

    shaped = [_shape_class(c) for c in raw_classes]
    active_classes = [c for c in shaped if c.get('is_active', 1)]
    past_classes   = [c for c in shaped if not c.get('is_active', 1)]
    total_enrolled = sum(c['enrolled_count'] for c in shaped)

    # Ensure default terms exist, then fetch them for the term-date cards
    seed_default_terms(g.tenant)
    terms = get_terms(g.tenant)

    # ─────────────────────────────────────────────────────────────────────
    # Calendar Context: Build week/month views with sessions
    # ─────────────────────────────────────────────────────────────────────
    today = _date.today()
    view_mode = request.args.get('view', 'week')  # 'week' or 'month'

    # Map class schedule_day to session objects for display
    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    short_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    # Build session list per day (from active_classes)
    sessions_by_day: dict[str, list] = {d: [] for d in day_names}
    for cls in active_classes:
        day = cls.get('schedule_day') or ''
        if day in sessions_by_day:
            sessions_by_day[day].append({
                'title': cls.get('title', cls.get('name', '')),
                'time': cls.get('schedule_time') or '—',
                'count': cls.get('enrolled_count', 0),
            })

    if view_mode == 'month':
        # Month view: render full calendar grid
        month_start_str = request.args.get('month_start')
        if month_start_str:
            try:
                month_start = _dt.fromisoformat(month_start_str).date()
            except (ValueError, TypeError):
                month_start = today.replace(day=1)
        else:
            month_start = today.replace(day=1)

        # Determine month boundaries
        if month_start.month == 12:
            month_end = month_start.replace(year=month_start.year + 1, month=1, day=1) - _td(days=1)
            next_month = month_start.replace(year=month_start.year + 1, month=1, day=1)
            prev_month = month_start.replace(day=1) - _td(days=1)
        else:
            month_end = (month_start.replace(day=1) + _td(days=32)).replace(day=1) - _td(days=1)
            next_month = (month_start.replace(day=1) + _td(days=32)).replace(day=1)
            prev_month = month_start.replace(day=1) - _td(days=1)

        # Build 6-week grid (may have grayed-out days from adjacent months)
        month_weeks = []
        current_date = month_start.replace(day=1)
        # Back up to Monday of first week
        current_date = current_date - _td(days=current_date.weekday())

        while len(month_weeks) < 6:
            week = []
            for _ in range(7):
                in_month = month_start.month == current_date.month
                day_obj = {
                    'label': str(current_date.day),
                    'is_today': current_date == today,
                    'in_month': in_month,
                    'iso': current_date.isoformat(),
                    'sessions': sessions_by_day.get(day_names[current_date.weekday()], []) if in_month else [],
                }
                week.append(day_obj)
                current_date += _td(days=1)
            month_weeks.append(week)
            if current_date > month_end:
                break

        ctx = {
            'view_mode': 'month',
            'month_weeks': month_weeks,
            'month_label': month_start.strftime('%B %Y'),
            'prev_month_start': prev_month.replace(day=1).isoformat(),
            'next_month_start': next_month.isoformat(),
        }
    else:
        # Week view: render 7-day grid
        week_start_str = request.args.get('week_start')
        if week_start_str:
            try:
                target_date = _dt.fromisoformat(week_start_str).date()
            except (ValueError, TypeError):
                target_date = today
        else:
            target_date = today

        # Find Monday of this week
        week_start = target_date - _td(days=target_date.weekday())
        week_end = week_start + _td(days=6)

        # Build 7-day list
        calendar_days = []
        for i, (full, short) in enumerate(zip(day_names, short_names)):
            current_date = week_start + _td(days=i)
            calendar_days.append({
                'full': full,
                'short': short,
                'label': current_date.strftime('%-d %b'),
                'iso': current_date.isoformat(),
                'is_today': current_date == today,
                'sessions': sessions_by_day.get(full, []),
            })

        # Build navigation dates
        prev_week = (week_start - _td(days=7)).isoformat()
        next_week = (week_start + _td(days=7)).isoformat()
        week_start_monday = week_start.isoformat()

        ctx = {
            'view_mode': 'week',
            'calendar_days': calendar_days,
            'week_label': f"{week_start.strftime('%d %b')} – {week_end.strftime('%d %b')}",
            'prev_week': prev_week,
            'next_week': next_week,
            'week_start_monday': week_start_monday,
        }

    # Merge all context variables
    ctx.update({
        'classes': shaped,
        'active_classes': active_classes,
        'future_classes': [],
        'past_classes': past_classes,
        'schedule_by_day': schedule,
        'all_students_json': json.dumps([{'id': u['id'], 'name': u['name'], 'identity': u['identity']} for u in all_students]),
        'all_teachers_json': json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        'total_enrolled': total_enrolled,
        'terms': terms,
        'terms_json': json.dumps([dict(t) for t in terms]),
        'active_page': 'classes',
        'today': today,
    })

    return render_vessel_template(template, **ctx)


@vessel_bp.route('/classes/new', methods=['GET', 'POST'])
@vessel_bp.route('/schedule/new', methods=['GET', 'POST'])
@require_vessel_auth
def class_new():
    archetype = g.tenant['elemental_affinity']
    template = 'schedule.html' if archetype == 'dojo' else 'classes.html'

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('Class name is required.', 'error')
            return redirect(url_for('vessel.classes'))

        create_class(
            g.tenant, name,
            instructor=request.form.get('instructor', '').strip() or None,
            schedule_day=request.form.get('schedule_day', '').strip() or None,
            schedule_time=request.form.get('schedule_time', '').strip() or None,
            capacity=request.form.get('capacity') or None,
        )
        flash(f'Class "{name}" scheduled.', 'success')
        return redirect(url_for('vessel.classes'))

    all_classes = get_classes(g.tenant)
    schedule = get_schedule_by_day(g.tenant)
    all_users = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ('student', 'teacher', 'stage_manager')]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']
    return render_vessel_template(
        template, classes=all_classes, schedule_by_day=schedule,
        all_students_json=json.dumps([{'id': u['id'], 'name': u['name'], 'identity': u['identity']} for u in all_students]),
        all_teachers_json=json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        total_enrolled=sum(len(u.get('enrolled_classes', [])) for u in all_users),
        active_page='classes', form_mode='new'
    )


@vessel_bp.route('/classes/<class_id>', methods=['GET', 'POST'])
@vessel_bp.route('/schedule/<class_id>', methods=['GET', 'POST'])
@require_vessel_auth
def class_edit(class_id):
    archetype = g.tenant['elemental_affinity']
    template = 'schedule.html' if archetype == 'dojo' else 'classes.html'
    cls = get_class(g.tenant, class_id)
    if not cls:
        abort(404)

    if request.method == 'POST':
        capacity_raw = request.form.get('capacity', '').strip()
        try:
            capacity = int(capacity_raw) if capacity_raw else 0
        except ValueError:
            capacity = 0
        fields = {
            'name': request.form.get('name', '').strip(),
            'instructor': request.form.get('instructor', '').strip() or None,
            'schedule_day': request.form.get('schedule_day', '').strip() or None,
            'schedule_time': request.form.get('schedule_time', '').strip() or None,
            'capacity': capacity,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        if fields['name']:
            update_class(g.tenant, class_id, **fields)
            flash('Class updated.', 'success')
        return redirect(url_for('vessel.classes'))

    all_classes = get_classes(g.tenant)
    schedule = get_schedule_by_day(g.tenant)
    all_users = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ('student', 'teacher', 'stage_manager')]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']
    return render_vessel_template(
        template, classes=all_classes, schedule_by_day=schedule,
        all_students_json=json.dumps([{'id': u['id'], 'name': u['name'], 'identity': u['identity']} for u in all_students]),
        all_teachers_json=json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        total_enrolled=sum(len(u.get('enrolled_classes', [])) for u in all_users),
        active_page='classes', form_mode='edit', editing=cls
    )


# ---------------------------------------------------------------------------
# Belt system (dojo archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/belt_system')
@require_vessel_auth
def belt_system():
    promotions = get_belt_promotions(g.tenant)
    belt_counts = get_belt_distribution(g.tenant)
    all_clients = get_clients(g.tenant)

    belt_order = ['White', 'Yellow', 'Orange', 'Green', 'Blue', 'Purple', 'Brown', 'Red', 'Black']
    belt_colors = {
        'White': '#d1d5db', 'Yellow': '#eab308', 'Orange': '#f97316',
        'Green': '#22c55e', 'Blue': '#3b82f6', 'Purple': '#a855f7',
        'Brown': '#92400e', 'Red': '#ef4444', 'Black': '#1f2937',
    }

    return render_vessel_template(
        'belt_system.html',
        promotions=promotions,
        belt_counts=belt_counts,
        belt_colors=belt_colors,
        members_by_belt={},
        active_page='belt_system',
    )


@vessel_bp.route('/belt_system/history')
@require_vessel_auth
def belt_history():
    """Full promotion history for all members."""
    promotions = get_belt_promotions(g.tenant, limit=500)
    return render_vessel_template(
        'belt_system.html',
        promotions=promotions,
        show_history=True,
        clients=[],
        belt_distribution=[],
        active_page='belt_system',
    )


@vessel_bp.route('/belt_system/promote', methods=['GET', 'POST'])
@require_vessel_auth
def belt_promote():
    belt_borders = {
        'White': '#d1d5db', 'Yellow': '#eab308', 'Orange': '#f97316',
        'Green': '#22c55e', 'Blue': '#3b82f6', 'Purple': '#a855f7',
        'Brown': '#92400e', 'Red': '#ef4444', 'Black': '#111827',
    }
    belt_colors = {
        'White': '#f9fafb', 'Yellow': '#fef9c3', 'Orange': '#ffedd5',
        'Green': '#dcfce7', 'Blue': '#dbeafe', 'Purple': '#f3e8ff',
        'Brown': '#fef3c7', 'Red': '#fee2e2', 'Black': '#1f2937',
    }

    if request.method == 'POST':
        client_id = request.form.get('client_id', '').strip()
        to_belt = request.form.get('to_belt', '').strip()
        instructor = request.form.get('instructor', '').strip() or None
        notes = request.form.get('notes', '').strip() or None

        if not client_id or not to_belt:
            flash('Member and target belt are required.', 'error')
        else:
            record_promotion(
                g.tenant, client_id, to_belt,
                to_belt_color=belt_colors.get(to_belt),
                to_belt_border=belt_borders.get(to_belt),
                instructor=instructor,
                notes=notes,
            )
            flash(f'Promotion to {to_belt} Belt recorded.', 'success')
        return redirect(url_for('vessel.belt_system'))

    members = get_clients(g.tenant)
    return render_vessel_template(
        'belt_system.html',
        promotions=get_belt_promotions(g.tenant),
        belt_counts=get_belt_distribution(g.tenant),
        belt_colors=belt_colors,
        members_by_belt={},
        members=members,
        active_page='belt_system',
        form_mode='promote',
    )


# ---------------------------------------------------------------------------
# Financials (owner + finance_access gated)
# ---------------------------------------------------------------------------

@vessel_bp.route('/financials')
@require_finance_access
def financials():
    from datetime import date as _date
    # Date filters from query string
    filter_month = request.args.get('month', type=int) or None
    filter_year = request.args.get('year', type=int) or None
    filter_date_from = request.args.get('date_from', '').strip() or None
    filter_date_to = request.args.get('date_to', '').strip() or None
    active_tab = request.args.get('tab', 'overview')

    ledger = get_ledger(g.tenant, limit=200)
    kpi = get_financial_kpi(g.tenant)

    archetype = g.tenant.get('elemental_affinity', '')
    pay_kpi = {}
    member_payments = []
    members_with_payments = []
    if archetype == 'gym':
        pay_kpi = get_payment_summary_kpi(g.tenant, month=filter_month, year=filter_year)
        member_payments = get_member_payments(
            g.tenant, month=filter_month, year=filter_year,
            date_from=filter_date_from, date_to=filter_date_to
        )
        members_with_payments = get_clients_with_payment_info(g.tenant, include_inactive=False)

    today = _date.today()
    return render_vessel_template(
        'financials.html', ledger=ledger, kpi=kpi, pay_kpi=pay_kpi,
        member_payments=member_payments, members_with_payments=members_with_payments,
        filter_month=filter_month, filter_year=filter_year,
        filter_date_from=filter_date_from, filter_date_to=filter_date_to,
        active_tab=active_tab,
        current_month=today.month, current_year=today.year,
        active_page='financials'
    )


@vessel_bp.route('/financials/new', methods=['GET', 'POST'])
@require_finance_access
def financial_new():
    if request.method == 'POST':
        entry_type = request.form.get('entry_type', '').strip()
        category = request.form.get('category', '').strip()
        amount_str = request.form.get('amount', '').strip()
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
                flash(f'{"Revenue" if entry_type == "revenue" else "Expense"} of ${amount:.2f} recorded.', 'success')
            except (ValueError, TypeError):
                flash('Invalid amount.', 'error')
        return redirect(url_for('vessel.financials'))

    from datetime import date as _date
    today = _date.today()
    ledger = get_ledger(g.tenant, limit=200)
    kpi = get_financial_kpi(g.tenant)
    archetype = g.tenant.get('elemental_affinity', '')
    pay_kpi = get_payment_summary_kpi(g.tenant) if archetype == 'gym' else {}
    members_with_payments = get_clients_with_payment_info(g.tenant) if archetype == 'gym' else []
    return render_vessel_template(
        'financials.html', ledger=ledger, kpi=kpi, pay_kpi=pay_kpi,
        member_payments=[], members_with_payments=members_with_payments,
        filter_month=None, filter_year=None, filter_date_from=None, filter_date_to=None,
        active_tab='overview', current_month=today.month, current_year=today.year,
        active_page='financials', form_mode='new'
    )


@vessel_bp.route('/financials/payment/new', methods=['POST'])
@require_finance_access
def payment_new():
    """Record a member payment (gym archetype)."""
    client_id = request.form.get('client_id', '').strip()
    amount_str = request.form.get('amount', '0').strip()
    sessions_str = request.form.get('sessions_purchased', '0').strip()
    method = request.form.get('payment_method', 'cash').strip()
    notes = request.form.get('notes', '').strip() or None
    period_month = request.form.get('period_month', type=int) or None
    period_year = request.form.get('period_year', type=int) or None
    next_due = request.form.get('next_payment_due', '').strip() or None

    if not client_id:
        flash('Member is required.', 'error')
        return redirect(url_for('vessel.financials', tab='payments'))
    try:
        amount = float(amount_str)
        sessions = int(sessions_str) if sessions_str else 0
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash('Invalid amount.', 'error')
        return redirect(url_for('vessel.financials', tab='payments'))

    create_member_payment(g.tenant, client_id, amount, sessions_purchased=sessions,
                          payment_method=method, notes=notes,
                          period_month=period_month, period_year=period_year, status='paid')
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


@vessel_bp.route('/api/financials/message-unpaid', methods=['POST'])
@require_finance_access
def api_message_unpaid():
    """Send a reminder to all members with overdue/pending payment status."""
    data = request.get_json(silent=True) or {}
    body = (data.get('message') or '').strip()
    members = get_clients_with_payment_info(g.tenant, include_inactive=False)
    targets = [m for m in members if m.get('payment_status') in ('overdue', 'pending')]
    # Email delivery via Resend (if configured)
    try:
        from shared_backend.services.email_service import get_resend
        resend = get_resend()
        sent = 0
        for m in targets:
            if m.get('email'):
                resend.Emails.send({
                    'from': f"{g.tenant['name']} <noreply@rayfitness.com>",
                    'to': [m['email']],
                    'subject': f"Payment reminder — {g.tenant['name']}",
                    'text': body or f"Hi {m['full_name'].split()[0]}, this is a friendly reminder that your membership payment is due. Please contact us to arrange payment. Thank you!",
                })
                sent += 1
        return jsonify({'ok': True, 'sent': sent, 'targets': len(targets)})
    except Exception:
        return jsonify({'ok': True, 'sent': 0, 'targets': len(targets),
                        'message': f'Message queued for {len(targets)} member(s) (email service not configured).'})


# ---------------------------------------------------------------------------
# Reporting dashboard (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/reporting')
@require_finance_access
def reporting():
    """Full KPI reporting dashboard: business health, retention, expansion."""
    kpi = get_reporting_kpi(g.tenant)
    recurring = get_recurring_expenses_summary(g.tenant)
    return render_vessel_template(
        'reporting.html', kpi=kpi, recurring=recurring, active_page='reporting'
    )


@vessel_bp.route('/reporting/expense/new', methods=['POST'])
@require_finance_access
def reporting_expense_new():
    """Add a cost entry (one-time or recurring) from the reporting page."""
    description   = request.form.get('description', '').strip() or None
    category      = request.form.get('category', 'overhead').strip()
    exp_category  = request.form.get('expense_category', 'other').strip()
    amount_str    = request.form.get('amount', '0').strip()
    is_recurring  = bool(request.form.get('is_recurring'))
    rec_interval  = request.form.get('recurring_interval', 'monthly').strip() or None
    next_rec      = request.form.get('next_recurrence', '').strip() or None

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
    flash(f'{"Recurring" if is_recurring else "One-time"} cost of €{amount:.2f} recorded.', 'success')
    return redirect(url_for('vessel.reporting'))


# ---------------------------------------------------------------------------
# Role / view switching
# ---------------------------------------------------------------------------

VALID_ROLES = {'owner', 'stage_manager', 'teacher', 'student', 'manager'}

# Each role redirects to its canonical landing page after a view switch
ROLE_REDIRECT = {
    'owner':         '/dashboard',
    'manager':       '/dashboard',
    'stage_manager': '/dashboard',
    'teacher':       '/ensemble-room',
    'student':       '/profile',
}

# identity_types that are permitted to preview other role views
_CAN_SWITCH = {'owner', 'stage_manager'}


def _can_switch_view(identity: dict) -> bool:
    """Return True if this identity is allowed to switch role-views.

    Owners always can. Stage managers (BigYes admins) also can so they can
    preview teacher/student experience without a separate owner account.
    Uses g.original_identity_type so the check still works while already
    previewing another role (identity_type may be overridden in session).
    """
    if identity.get('is_owner'):
        return True
    # Use the real identity type from the DB, not the session-switched one
    real_type = getattr(g, 'original_identity_type', identity.get('identity_type', ''))
    return real_type in _CAN_SWITCH


@vessel_bp.route('/switch-role/<role>')
@require_vessel_auth
def switch_role(role):
    """Switch the active view role and redirect to that role's home page.

    Permitted for vessel owners and stage managers. Switching to 'owner'
    clears the override so the user returns to their natural identity.
    """
    if role not in VALID_ROLES:
        abort(404)
    if not _can_switch_view(g.current_identity):
        abort(403)
    if role == 'owner':
        session.pop('vessel_active_role', None)
    else:
        session['vessel_active_role'] = role
    return redirect(ROLE_REDIRECT.get(role, '/dashboard'))


def _ensure_owner_client(tenant: dict, person: dict, target_role: str) -> None:
    """Upsert a by_clients row for the owner so they can fully participate in
    every view without a separate account.

    Called whenever an owner (or stage manager with switch access) changes their
    active role via the scene-switcher.  The identity column is set to the target
    role so that every query that filters by identity (messaging, callboard
    all_students blast, etc.) naturally includes the owner.

    Side-effects when switching to 'student':
      - is_volunteer is set to 1 (they can claim shifts)
      - the owner is enrolled in every active class so they receive challenges
        targeted at any class

    Side-effects when switching to 'teacher':
      - enrolled in every active class so they can see and deploy challenges
        in the context of any class

    Parameters
    ----------
    tenant      Current vessel tenant dict (from g.tenant).
    person      Current person dict (from g.current_person).
    target_role One of the VALID_ROLES strings ('student', 'teacher', etc.).
    """
    from vessel_engine.db import _p, _db
    from database import fetch_one as _fetch_one, fetch_all as _fetch_all, execute as _exec

    p, db = _p(tenant), _db(tenant)
    email     = person['email']
    full_name = person.get('full_name') or email.split('@')[0].replace('.', ' ').title()

    # Map scene-switcher role names to by_clients identity values
    identity_map = {
        'student':       'student',
        'teacher':       'teacher',
        'stage_manager': 'stage_manager',
        'owner':         'stage_manager',  # owner falls back to SM identity
    }
    identity = identity_map.get(target_role, 'stage_manager')

    import uuid as _uuid

    existing = _fetch_one(
        f"SELECT id FROM {p}_clients WHERE email = ?", (email,), db=db
    )

    if existing:
        client_id = existing['id']
        # Update identity to reflect the new active role; always keep is_active
        _exec(
            f"UPDATE {p}_clients SET identity = ?, full_name = ?, is_active = 1 "
            f"WHERE email = ?",
            (identity, full_name, email), db=db
        )
    else:
        client_id = str(_uuid.uuid4())
        _exec(
            f"INSERT INTO {p}_clients "
            f"(id, full_name, email, identity, role_type, is_volunteer, points, "
            f"must_change_password, is_active, created_at) "
            f"VALUES (?, ?, ?, ?, ?, 0, 0, 0, 1, CURRENT_TIMESTAMP)",
            (client_id, full_name, email, identity, 'Company_Player'), db=db
        )

    # Mark as volunteer in student mode so the shift pool is accessible
    if target_role == 'student':
        _exec(
            f"UPDATE {p}_clients SET is_volunteer = 1 WHERE id = ?",
            (client_id,), db=db
        )

    # Enroll in all active classes when acting as student or teacher so they
    # can receive/deploy challenges in any class context.
    # First check which classes the owner is NOT already enrolled in, then
    # insert only the missing ones.  This avoids duplicate rows regardless of
    # whether a UNIQUE constraint exists on the enrollments table.
    if target_role in ('student', 'teacher'):
        class_ids = _fetch_all(
            f"SELECT id FROM {p}_classes WHERE is_active = 1", (), db=db
        )
        existing = {
            row['class_id']
            for row in _fetch_all(
                f"SELECT class_id FROM {p}_enrollments WHERE client_id = ?",
                (client_id,), db=db
            )
        }
        for cls in class_ids:
            if cls['id'] not in existing:
                _exec(
                    f"INSERT INTO {p}_enrollments (id, client_id, class_id) "
                    f"VALUES (?, ?, ?)",
                    (str(_uuid.uuid4()), client_id, cls['id']), db=db
                )


@vessel_bp.route('/switch-view/<role>')
@require_vessel_auth
def switch_view(role):
    """Alias for /switch-role used by the _scene_switcher partial.

    Permitted for vessel owners and stage managers. When an owner or stage
    manager switches views, their by_clients record is upserted to match the
    target role so the entire UI (profile, messaging, challenges, callboard
    blasts) treats them as a real participant in that role.
    """
    if role not in VALID_ROLES:
        abort(404)
    if not _can_switch_view(g.current_identity):
        abort(403)
    session['vessel_active_role'] = role
    # Provision / sync the owner's vessel client record for the target role
    if g.current_person:
        _ensure_owner_client(g.tenant, g.current_person, role)
    return redirect(ROLE_REDIRECT.get(role, '/dashboard'))


# ---------------------------------------------------------------------------
# BigYes backstage routes (stage manager view)
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/callboard')
@require_vessel_auth
def backstage_callboard():
    """Render the callboard page for stage managers.

    Shapes raw class rows into the {title, schedule, id} dict the template
    expects, loads the transmission log from the DB, and passes all members
    for the audience search.
    """
    raw_classes = get_classes(g.tenant)
    # Shape: templates use cls.title and cls.schedule (not raw DB column names)
    all_classes = [
        {
            'id':       c['id'],
            'title':    c.get('name') or c.get('title') or '',
            'schedule': (
                f"{c.get('schedule_day', '') or ''} "
                f"{c.get('schedule_time', '') or ''}".strip()
            ),
        }
        for c in raw_classes
    ]
    all_members = get_clients_as_users(g.tenant)
    mail_logs   = get_callboard_logs(g.tenant, limit=200)
    return render_vessel_template(
        'callboard.html',
        all_classes=all_classes,
        all_members=all_members,
        mail_logs=mail_logs,
        preset_member=None,
        active_page='callboard',
    )


@vessel_bp.route('/performers')
@require_vessel_auth
def performers():
    ctx = _build_bigyes_context(
        g.tenant,
        show_roster=True,
        show_section=None,
        active_page='performers',
    )
    return render_vessel_template('admin.html', **ctx)


@vessel_bp.route('/backstage/shows')
@require_vessel_auth
def backstage_shows():
    from vessel_engine.db import _p, _db, _table_exists
    from database import fetch_all as _fetch_all

    ctx = _build_bigyes_context(
        g.tenant,
        show_roster=False,
        show_section='shows_bookings',
        active_page='shows',
    )

    # Build shows-with-cast JSON for the bookings panel
    p, db = _p(g.tenant), _db(g.tenant)
    shows_with_cast = []
    for show in ctx.get('shows', []):
        cast = []
        if _table_exists(db, f'{p}_show_cast'):
            rows = _fetch_all(
                f"SELECT sc.performer_id, c.full_name "
                f"FROM {p}_show_cast sc LEFT JOIN {p}_clients c ON c.id = sc.performer_id "
                f"WHERE sc.show_id = ?",
                (show['id'],), db=db
            )
            cast = [{'id': r['performer_id'], 'name': r['full_name'] or ''} for r in rows]
        shows_with_cast.append({**dict(show), 'cast': cast})

    ctx['shows_with_cast_json'] = json.dumps(shows_with_cast)
    return render_vessel_template('admin.html', **ctx)


@vessel_bp.route('/backstage/scene-library')
@require_vessel_auth
def backstage_scene_library():
    return render_vessel_template(
        'scene_library.html',
        scenes=[],
        items=[],
        categories=[],
        counts={},
        active_page='scene_library',
    )


@vessel_bp.route('/backstage/reports')
@require_vessel_auth
def backstage_reports():
    return render_vessel_template(
        'reports.html',
        active_page='reports',
    )


@vessel_bp.route('/backstage/activity-log')
@require_vessel_auth
def backstage_activity_log():
    """Render the activity audit log with optional name/role/date filters.

    Only accessible to stage_manager and owner roles via require_vessel_auth.
    Query params:
        name      – substring match on actor name or email
        role      – exact match on actor_role
        date_from – ISO date lower bound (inclusive)
        date_to   – ISO date upper bound (inclusive)
    """
    filter_role      = request.args.get('role', '').strip() or None
    filter_name      = request.args.get('name', '').strip()
    filter_date_from = request.args.get('date_from', '').strip()
    filter_date_to   = request.args.get('date_to', '').strip()

    entries = get_activity_log(
        g.tenant,
        name_query=filter_name or None,
        role_filter=filter_role,
        date_from=filter_date_from or None,
        date_to=filter_date_to or None,
    )

    # Normalise for template: rename created_at → timestamp, action → message
    for e in entries:
        e['timestamp'] = e.get('created_at', '')
        e['message']   = e.get('action', '') + (f' — {e["detail"]}' if e.get('detail') else '')
        e['actor_name'] = e.get('actor_name') or e.get('actor_email', '—')

    return render_vessel_template(
        'activity_log.html',
        entries=entries,
        filter_role=filter_role or '',
        filter_name=filter_name,
        filter_date_from=filter_date_from,
        filter_date_to=filter_date_to,
        active_page='activity_log',
    )


@vessel_bp.route('/backstage/finances')
@require_vessel_auth
def backstage_finances():
    ledger = get_ledger(g.tenant)
    kpi = get_financial_kpi(g.tenant)
    all_classes = get_classes(g.tenant)
    all_shows = get_shows(g.tenant)

    filter_date_from = request.args.get('date_from', '')
    filter_date_to = request.args.get('date_to', '')

    total_gross = sum(e['amount'] for e in ledger if e['entry_type'] == 'revenue')
    total_expenses = sum(e['amount'] for e in ledger if e['entry_type'] == 'expense')

    # Summarise revenue by class (using class name to match ledger descriptions)
    # Build enrollment counts per class
    all_users_fin = get_clients_as_users(g.tenant)
    enroll_map_fin: dict = {}
    for u in all_users_fin:
        for ec in u.get('enrolled_classes', []):
            enroll_map_fin[ec['id']] = enroll_map_fin.get(ec['id'], 0) + 1

    class_balances = []
    for c in all_classes:
        enrolled = enroll_map_fin.get(c['id'], 0)
        fee_str = c.get('fee') or ''
        try:
            fee_val = float(fee_str.replace('€', '').replace(',', '').strip())
        except (ValueError, AttributeError):
            fee_val = 0.0
        gross = fee_val * enrolled
        class_balances.append({
            'id':         c['id'],
            'title':      c['name'],
            'enrolled':   enrolled,
            'per_student': fee_val,
            'gross':      gross,
            'fees':       0.0,
            'net':        gross,
        })

    # Summarise revenue by show
    show_balances = []
    for s in all_shows:
        tickets = s.get('tickets_sold') or 0
        gross = float(s.get('revenue_override') or 0)
        cost_str = s.get('cost') or ''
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

    return render_vessel_template(
        'finances.html',
        ledger=ledger,
        kpi=kpi,
        total_gross=total_gross,
        total_expenses=total_expenses,
        net_balance=total_gross - total_expenses,
        class_balances=class_balances,
        show_balances=show_balances,
        filter_date_from=filter_date_from,
        filter_date_to=filter_date_to,
        active_page='backstage_finances',
    )


# ---------------------------------------------------------------------------
# Ensemble room (teacher view)
# ---------------------------------------------------------------------------

DAYS_ORDER = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

@vessel_bp.route('/ensemble-room')
@require_vessel_auth
def ensemble_room():
    """Render the teacher Ensemble Room with real enrollment data per class."""
    raw_classes = get_classes(g.tenant, include_inactive=True)
    # get_clients_as_users includes enrolled_classes per client
    all_clients = get_clients_as_users(g.tenant)

    # Build enrollment map: class_id -> shaped student list
    enrollment_map = {}
    for client in all_clients:
        for ec in client.get('enrolled_classes', []):
            enrollment_map.setdefault(ec['id'], []).append({
                'id':       client['id'],
                'name':     client['name'],
                'initials': client['initials'],
                'pts':      client.get('points', 0),
                'streak':   0,
                'tint':     client['tint'],
                'email':    client.get('email', ''),
                'identity': client.get('identity', 'student'),
            })

    def _shape(c):
        """Shape a raw class into the object ensemble_room.html expects."""
        day   = c['schedule_day'] or ''
        time_ = c['schedule_time'] or ''
        sched = f"{day} {time_}".strip() or 'TBD'
        return {
            'id':            c['id'],
            'title':         c['name'],
            'name':          c['name'],
            # JS template reads c.sched / c.cap / c.term / c.room
            'sched':         sched,
            'cap':           c['capacity'] or 0,
            'term':          'Spring 2026',
            'room':          '',
            # Jinja week-strip aliases
            'schedule':      sched,
            'schedule_day':  day,
            'schedule_time': time_,
            'time':          time_,
            'day':           day,
            'instructor':    c['instructor'] or '',
            'capacity':      c['capacity'] or 0,
            'is_active':     c['is_active'],
            'students':      enrollment_map.get(c['id'], []),
        }

    shaped         = [_shape(c) for c in raw_classes]
    active_classes = [c for c in shaped if c.get('is_active') in (1, '1', True)]
    past_classes   = [c for c in shaped if c.get('is_active') in (0, '0', False, None)]

    from datetime import date as _date, timedelta as _td
    _today      = _date.today()
    _week_start = _today - _td(days=_today.weekday())
    _day_idx_er = {d: i for i, d in enumerate(DAYS_ORDER)}
    week_days = []
    for d in DAYS_ORDER:
        day_date = _week_start + _td(days=_day_idx_er[d])
        week_days.append({
            'day':      d,
            'short':    day_date.strftime('%a'),
            'date':     day_date.strftime('%-d %b'),
            'date_num': day_date.strftime('%-d'),
            'iso':      day_date.isoformat(),
            'is_today': day_date == _today,
            'classes':  [c for c in active_classes if c['schedule_day'] == d],
        })

    classes_json = json.dumps([{
        'id':         c['id'],
        'title':      c['title'],
        'sched':      c['sched'],
        'day':        c['day'],
        'time':       c['time'],
        'instructor': c['instructor'],
        'students':   c['students'],
        'status':     'active' if c['is_active'] else 'past',
        'cap':        c['cap'],
        'term':       c['term'],
        'room':       c['room'],
    } for c in shaped])

    # All members available to be added to a class (for the class-modal picker)
    all_students_json = json.dumps([{
        'id':       u['id'],
        'name':     u['name'],
        'initials': u['initials'],
        'pts':      u.get('points', 0),
        'streak':   0,
        'tint':     u['tint'],
        'email':    u.get('email', ''),
        'identity': u.get('identity', 'student'),
    } for u in all_clients if u.get('identity') in ('student', 'teacher')])

    # Fetch recent challenges for the teacher's review panel.
    # Build a clean subset of fields so no Undefined values leak into JSON.
    recent_challenges = []
    try:
        from vessel_engine.db import _p, _db
        _pre, _vdb = _p(g.tenant), _db(g.tenant)
        rows = _vdb.execute(
            f"SELECT id, title, prompt, posted_by_name, class_id, created_at "
            f"FROM {_pre}_challenges ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
        for r in rows:
            title = r['title'] or r['prompt'] or ''
            recent_challenges.append({
                'id': r['id'] or '',
                'title': title,
                'prompt': title,
                'posted_by_name': r['posted_by_name'] or '',
                'class_id': r['class_id'] or '',
                'created_at': r['created_at'] or '',
            })
    except Exception:
        # If the challenges table doesn't exist or has schema issues,
        # just pass an empty list rather than crashing the whole page.
        pass

    return render_vessel_template(
        'ensemble_room.html',
        classes=shaped,
        active_classes=active_classes,
        future_classes=[],
        past_classes=past_classes,
        week_days=week_days,
        classes_json=classes_json,
        all_students_json=all_students_json,
        students=all_clients,
        recent_challenges=recent_challenges,
        recent_challenges_json=json.dumps(recent_challenges),
        active_page='ensemble_room',
    )


# ---------------------------------------------------------------------------
# Profile, Privacy, Comms pages
# ---------------------------------------------------------------------------

@vessel_bp.route('/profile')
@require_vessel_auth
def profile():
    """Render the current user's profile page."""
    from vessel_engine.db import _p, _db

    from database import fetch_all
    person = g.current_person
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    user = dict(client) if client else {'id': '', 'yes_and_points': 0, 'is_volunteer': False}
    if client and g.current_identity.get('points'):
        user['yes_and_points'] = g.current_identity['points']
    student_id = user.get('id', '')

    # Shape enrolled classes into the format profile.html expects
    shaped_classes = []
    if student_id:
        rows = fetch_all(
            f"SELECT c.id, c.name, c.schedule_day, c.schedule_time, c.instructor "
            f"FROM {p}_enrollments e "
            f"JOIN {p}_classes c ON c.id = e.class_id "
            f"WHERE e.client_id = ? ORDER BY c.name",
            (student_id,), db=db
        )
        # Build a name→email map for teachers so we can pass teacher_email to the template
        _teacher_email_map: dict[str, str] = {}
        from database import fetch_all as _fa_local
        for _t in _fa_local(
            f"SELECT full_name, email FROM {_p(g.tenant)}_clients "
            f"WHERE identity = 'teacher' AND is_active = 1 AND email IS NOT NULL",
            db=_db(g.tenant)
        ):
            _teacher_email_map[(_t['full_name'] or '').strip()] = _t['email'] or ''

        for c in rows:
            day = c.get('schedule_day') or ''
            time = c.get('schedule_time') or ''
            instructor = c.get('instructor') or '—'
            parts = instructor.split()
            initials = (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else instructor[:2].upper()
            shaped_classes.append({
                'id': c['id'],
                'title': c['name'],
                'schedule': f"{day} {time}".strip() or 'TBD',
                'teacher_name': instructor,
                'teacher_initials': initials,
                'teacher_email': _teacher_email_map.get(instructor.strip(), ''),
                'start_date': '',
                'end_date': '',
            })

    # Build shows + shifts for volunteer section
    all_shows = get_shows(g.tenant)
    all_shifts = get_shifts(g.tenant)

    # get_shifts now JOINs _clients, so student_name is already resolved per row.
    # Build initials locally for the JS avatar chip.
    def _initials(name: str) -> str:
        parts = (name or '').split()
        return (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else (name or '')[:2].upper()

    shifts_by_show: dict = {}
    for shift in all_shifts:
        shifts_by_show.setdefault(shift['show_id'], []).append(shift)

    shows_with_slots = []
    for show in all_shows:
        slots = shifts_by_show.get(show['id'], [])
        shows_with_slots.append({
            'id':    show['id'],
            'title': show['title'],
            'day':   show.get('day') or show.get('date') or '',
            'time':  show.get('time') or '',
            'date':  show.get('date') or '',
            'slots': [
                {
                    'id':         s['id'],
                    'role':       s.get('role') or 'Volunteer',
                    'student_id': s.get('student_id'),
                    'who':        s.get('student_name') or '',
                    'initials':   _initials(s.get('student_name') or ''),
                }
                for s in slots
            ],
        })

    # Fetch trophies and contacts for the current student.
    # Pass superadmin emails as hidden so owner-ghost rows don't appear in
    # the messaging dropdown for regular students.
    _check_and_award_trophies(g.tenant, person['email'])
    trophies = get_student_trophies(g.tenant, person['email'])
    _caller_is_superadmin = person.get('email', '') in _SUPERADMIN_EMAILS
    _caller_identity = (g.current_identity or {}).get('identity_type', 'student')
    contacts = get_students_for_messaging(
        g.tenant, person['email'],
        hidden_emails=None if _caller_is_superadmin else _SUPERADMIN_EMAILS,
        classmates_only=(_caller_identity == 'student'),
    )

    # ── Points breakdown stats ──────────────────────────────────────────────
    # Count real activity rows so the profile stats bars reflect actual data.
    # Points per action: attendance +10, challenge response +15, shift +20.
    attendance_count   = 0
    challenges_count   = 0
    shifts_claimed     = 0
    if student_id:
        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_attendance WHERE client_id = ?",
            (student_id,), db=db
        )
        attendance_count = row['n'] if row else 0

        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_challenge_responses WHERE student_id = ?",
            (student_id,), db=db
        )
        challenges_count = row['n'] if row else 0

        # Wins = responses by this student marked as favorite by a teacher
        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_challenge_ratings r "
            f"JOIN {p}_challenge_responses cr ON cr.id = r.response_id "
            f"WHERE cr.student_id = ? AND r.is_favorite = 1",
            (student_id,), db=db
        )
        challenges_wins = row['n'] if row else 0

        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_volunteer_shifts "
            f"WHERE student_id = ? AND status = 'accepted'",
            (student_id,), db=db
        )
        shifts_claimed = row['n'] if row else 0

    attendance_pts  = attendance_count * 10
    # +1 pt per submission, +10 pts per win (teacher-marked favourite)
    challenge_pts   = challenges_count * 1 + challenges_wins * 10
    shift_pts       = shifts_claimed   * 20
    total_pts       = user.get('yes_and_points', 0)

    # Bar width: each bar shows the activity's contribution as a % of 100-pt
    # milestone, capped at 100 so the bar never overflows.
    def _bar(pts: int) -> int:
        """Return bar fill percentage (0–100) for a single activity bucket."""
        return min(pts % 100 or (100 if pts >= 100 else 0), 100)

    points_breakdown = {
        'attendance_count':  attendance_count,
        'attendance_pts':    attendance_pts,
        'attendance_bar':    _bar(attendance_pts),
        'challenges_count':  challenges_count,
        'challenges_wins':   challenges_wins,
        'challenge_pts':     challenge_pts,
        'challenge_bar':     _bar(challenge_pts),
        'shifts_claimed':    shifts_claimed,
        'shift_pts':         shift_pts,
        'shift_bar':         _bar(shift_pts),
        'total_pts':         total_pts,
        'total_bar':         min(total_pts % 100 or (100 if total_pts >= 100 else 0), 100),
    }

    return render_vessel_template(
        'profile.html',
        user=user,
        student_id=student_id,
        classes=shaped_classes,
        shows_json=json.dumps(shows_with_slots),
        trophies=trophies,
        contacts_json=json.dumps(contacts),
        points_breakdown=points_breakdown,
        active_page='profile',
    )


@vessel_bp.route('/volunteer-shifts')
@require_vessel_auth
def volunteer_shifts():
    """Render the volunteer shifts page for students.

    Only shows shifts explicitly assigned to the current student (status in
    'requested', 'accepted').  All-open shifts are never exposed here — that
    view belongs to the stage manager admin panel.

    Template receives:
        shifts_json  – list of shift dicts grouped by show, scoped to this student.
        sm_email     – stage manager email for the "message SM" flow (str or '').
    """
    from vessel_engine.db import _p, _db
    from database import fetch_all, fetch_one

    person = g.current_person
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    user = dict(client) if client else {'id': '', 'yes_and_points': 0, 'is_volunteer': False}

    # --- Fetch only this student's assigned shifts (requested + accepted) ---
    my_shifts = get_student_shifts(g.tenant, user.get('id', '')) if user.get('id') else []

    # Group by show for display; each entry carries show metadata from the JOIN.
    shows_map: dict = {}
    for s in my_shifts:
        sid = s['show_id']
        if sid not in shows_map:
            shows_map[sid] = {
                'id':    sid,
                'title': s.get('show_title') or '',
                'day':   s.get('day') or '',
                'time':  s.get('time') or '',
                'date':  s.get('date') or '',
                'shifts': [],
            }
        shows_map[sid]['shifts'].append({
            'id':     s['id'],
            'role':   s.get('role') or 'Volunteer',
            'status': s.get('status') or 'requested',  # 'requested' | 'accepted'
        })

    shows_with_shifts = list(shows_map.values())

    # --- Resolve stage manager email for the "message SM" button ---
    sm_row = fetch_one(
        f"SELECT email FROM {p}_clients WHERE identity = 'stage_manager' LIMIT 1",
        db=db,
    )
    sm_email = sm_row['email'] if sm_row else ''

    return render_vessel_template(
        'volunteer_shifts.html',
        user=user,
        student_id=user.get('id', ''),
        shows_json=json.dumps(shows_with_shifts),
        sm_email=sm_email,
        active_page='volunteer_shifts',
    )


@vessel_bp.route('/backstage/volunteer-shifts')
@require_vessel_auth
def backstage_volunteer_shifts():
    """Stage manager view: full volunteer shift roster across all shows.

    Unlike the student-facing /volunteer-shifts page (which scopes to the
    logged-in student's own assignments), this view surfaces every show and
    every shift slot so the stage manager can assign, reassign, or clear
    volunteers across the entire season.

    Template receives:
        shows           – all shows ordered by date DESC.
        shifts          – all shift rows, JOIN-resolved with student_name.
        users           – all active clients for the assign modal dropdown.
        roster_json     – JSON-serialised user list for the assign modal.
        active_page     – 'backstage_volunteer_shifts'.
    """
    ctx = _build_bigyes_context(
        g.tenant,
        active_page='backstage_volunteer_shifts',
    )
    # all_shows ordered DESC already; re-order ASC for the roster page so the
    # nearest upcoming show is at the top and stage managers read chronologically.
    ctx['shows'] = sorted(
        ctx['shows'],
        key=lambda s: (s.get('date') or '9999-12-31', s.get('time') or ''),
    )
    return render_vessel_template('backstage_volunteer_shifts.html', **ctx)


@vessel_bp.route('/privacy')
def privacy():
    """Render the privacy policy page (public — no auth required)."""
    return render_vessel_template('privacy.html', active_page='privacy')


@vessel_bp.route('/settings')
@require_vessel_auth
def settings():
    """Render the account settings page."""
    return render_vessel_template('settings.html', active_page='settings')


@vessel_bp.route('/profile/edit')
@require_vessel_auth
def profile_edit():
    """Profile editing — redirect to settings page (universal handler)."""
    return redirect(url_for('vessel.settings'))


@vessel_bp.route('/privacy-policy.html')
@vessel_bp.route('/privacy-policy')
def privacy_policy():
    """Redirect legacy privacy policy URL to the vessel privacy page (public)."""
    return redirect('/privacy')


@vessel_bp.route('/backstage/comms')
@require_vessel_auth
def backstage_comms():
    """Render the communications blast page."""
    classes = get_classes(g.tenant)
    # get_clients_as_users provides .name and .identity fields comms.html expects
    members = get_clients_as_users(g.tenant)

    # Phase 7.4s -- a teacher may only message students enrolled in their OWN
    # classes; only stage managers/owners/managers can blast "any student in
    # any class" (all_members / all_students / all_teachers / another
    # teacher's class). Scope the dropdown data here, and the real
    # enforcement lives server-side in api_comms_send_blast below -- this is
    # just so a teacher's compose screen doesn't even list classes/students
    # that request would reject anyway.
    identity_type = (g.current_identity.get('identity_type') or '').strip().lower()
    if identity_type == 'teacher':
        teacher_name = (g.current_person.get('full_name') or '').strip().lower()
        classes = [c for c in classes if (c.get('instructor') or '').strip().lower() == teacher_name]
        teacher_class_ids = {c['id'] for c in classes}
        members = [
            m for m in members
            if any(ec.get('id') in teacher_class_ids for ec in (m.get('enrolled_classes') or []))
        ]

    return render_vessel_template(
        'comms.html',
        mail_logs=[],
        members=members,
        classes=classes,
        preset_member=None,
        active_page='comms',
    )


# ---------------------------------------------------------------------------
# API — Backstage sync endpoints
# ---------------------------------------------------------------------------

def _scraper():
    import sys, os
    scripts_dir = os.path.join(os.path.dirname(__file__), '..', 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import scrape_bigyes
    return scrape_bigyes


@vessel_bp.route('/api/backstage/shows')
@require_vessel_auth
def api_shows_list():
    shows = get_shows(g.tenant)
    return jsonify({"ok": True, "shows": [dict(s) for s in shows]})


@vessel_bp.route('/api/backstage/sync-classes', methods=['POST'])
@require_vessel_auth
def api_sync_classes():
    try:
        result = _scraper().scrape_classes_into(g.tenant)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@vessel_bp.route('/api/backstage/box-office/sync', methods=['POST'])
@require_vessel_auth
def api_box_office_sync():
    """Scrape new show listings from the live site."""
    try:
        result = _scraper().scrape_shows_into(g.tenant)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@vessel_bp.route('/api/shows/sync-booking', methods=['POST'])
@require_vessel_auth
def api_sync_booking_status():
    """Scrape sold-out status for existing shows."""
    try:
        result = _scraper().sync_booking_status(g.tenant)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


# ---------------------------------------------------------------------------
# API — Show management
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/create', methods=['POST'])
@require_vessel_auth
def api_show_create():
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    if not title:
        return jsonify({"ok": False, "error": "Title is required."}), 400
    show_id = create_show(
        g.tenant,
        title=title,
        day=data.get('day') or None,
        time=data.get('time') or None,
        show_type_id=data.get('show_type_id') or None,
        date=data.get('date') or None,
        cost=data.get('cost') or None,
        capacity=int(data['capacity']) if data.get('capacity') else 0,
        cast_ids=data.get('cast_ids') or [],
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'show_created', f'Show "{title}" created', request.remote_addr)
    return jsonify({"ok": True, "show_id": show_id})


@vessel_bp.route('/api/show/update/<show_id>', methods=['POST'])
@require_vessel_auth
def api_show_update(show_id):
    data = request.get_json(silent=True) or {}
    fields = {k: v for k, v in data.items()
              if k in {'title', 'day', 'time', 'show_type_id', 'date', 'cost',
                       'capacity', 'tickets_sold', 'revenue_override'}}
    if 'capacity' in fields and fields['capacity'] is not None:
        fields['capacity'] = int(fields['capacity'])
    if 'tickets_sold' in fields and fields['tickets_sold'] is not None:
        fields['tickets_sold'] = int(fields['tickets_sold'])
    update_show(g.tenant, show_id, **fields)
    return jsonify({"ok": True})


@vessel_bp.route('/api/show/delete/<show_id>', methods=['POST'])
@require_vessel_auth
def api_show_delete(show_id):
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'show_deleted', f'Show {show_id} deleted', request.remote_addr)
    delete_show(g.tenant, show_id)
    return jsonify({"ok": True})


@vessel_bp.route('/api/shows/delete-all', methods=['POST'])
@require_vessel_auth
def api_shows_delete_all():
    count = delete_all_shows(g.tenant)
    return jsonify({"ok": True, "deleted": count})


# ---------------------------------------------------------------------------
# API — Bulk soft-delete + 24-hour undo restore
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/members/bulk-delete', methods=['POST'])
@require_vessel_auth
def api_members_bulk_delete():
    """Soft-delete a list of member IDs; restorable within 24 hours.

    Expects JSON body: {"ids": ["uuid1", "uuid2", ...]}.
    Returns: {"ok": true, "deleted": <count>, "entity_type": "member"}.

    Superadmin / owner email rows are silently excluded from deletion to
    prevent the owner from accidentally nuking their own vessel account.
    """
    data = request.get_json(silent=True) or {}
    ids = [str(i) for i in data.get('ids', []) if i]
    if not ids:
        return jsonify({"ok": False, "error": "No IDs provided"}), 400

    # Resolve superadmin client IDs so the owner can never be bulk-deleted
    from vessel_engine.db import _p, _db, _table_exists as _tbl_exists
    from database import fetch_all as _fetch_all
    p, db = _p(g.tenant), _db(g.tenant)
    superadmin_emails = _SUPERADMIN_EMAILS
    placeholders = ','.join('?' * len(superadmin_emails))
    superadmin_ids = {
        row['id']
        for row in _fetch_all(
            f"SELECT id FROM {p}_clients WHERE email IN ({placeholders})",
            tuple(superadmin_emails), db=db
        )
    } if _tbl_exists(db, f'{p}_clients') else set()

    safe_ids = [i for i in ids if i not in superadmin_ids]
    if not safe_ids:
        return jsonify({"ok": False, "error": "Cannot delete the owner accounts."}), 400

    count = soft_delete_members_bulk(g.tenant, safe_ids)
    skipped = len(ids) - len(safe_ids)
    return jsonify({"ok": True, "deleted": count, "skipped": skipped, "entity_type": "member"})


@vessel_bp.route('/api/person/delete', methods=['POST'])
@require_vessel_auth
def api_person_delete():
    """Soft-delete a single member from the edit-user modal.

    Wraps the bulk-delete logic; accessible to owners, finance-enabled users,
    and stage managers. Superadmin rows are excluded from deletion.

    Args (JSON body):
        person_id (str): Vessel client row id to soft-delete.
    Returns:
        {"ok": true}  on success.
        {"ok": false, "error": "..."} on failure.
    """
    from vessel_engine.auth import require_finance_access as _rfa
    from vessel_engine.db import _p, _db, _table_exists as _tbl

    # Access guard — owners, finance-enabled users, and stage managers may delete.
    identity = getattr(g, 'current_identity', None) or {}
    is_owner   = bool(identity.get('is_owner'))
    has_finance = bool(identity.get('can_view_finances'))
    is_sm      = identity.get('identity_type') == 'stage_manager'
    if not (is_owner or has_finance or is_sm):
        return jsonify({"ok": False, "error": "Permission denied."}), 403

    data = request.get_json(silent=True) or {}
    person_id = (data.get('person_id') or data.get('user_id') or '').strip()
    if not person_id:
        return jsonify({"ok": False, "error": "person_id required"}), 400

    # Block deletion of superadmin rows.
    p, db = _p(g.tenant), _db(g.tenant)
    if _tbl(db, f'{p}_clients'):
        row = fetch_one(f"SELECT email FROM {p}_clients WHERE id = ?", (person_id,), db=db)
        if row and (row.get('email', '') in _SUPERADMIN_EMAILS):
            return jsonify({"ok": False, "error": "Cannot delete the owner account."}), 400

    count = soft_delete_members_bulk(g.tenant, [person_id])
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_deleted',
               f'Soft-deleted member {person_id}',
               request.remote_addr)
    return jsonify({"ok": True, "deleted": count})


@vessel_bp.route('/api/bulk-restore', methods=['POST'])
@require_vessel_auth
def api_bulk_restore():
    """Restore soft-deleted members within the 24-hour window.

    Expects JSON body: {"ids": [...], "entity_type": "member"}.
    Returns: {"ok": true, "restored": <count>}.
    """
    data = request.get_json(silent=True) or {}
    ids = [str(i) for i in data.get('ids', []) if i]
    entity_type = data.get('entity_type', '')
    if not ids or entity_type != 'member':
        return jsonify({"ok": False, "error": "Invalid payload"}), 400
    count = restore_bulk(g.tenant, entity_type, ids)
    return jsonify({"ok": True, "restored": count})


@vessel_bp.route('/api/show-types', methods=['GET'])
@require_vessel_auth
def api_show_types():
    return jsonify(get_show_types(g.tenant))


# ---------------------------------------------------------------------------
# API — Volunteer pool & shift assignment
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/volunteer/designate', methods=['POST'])
@require_vessel_auth
def api_volunteer_designate():
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can manage the volunteer pool."}), 403
    data = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400
    update_client_extended(g.tenant, student_id, is_volunteer=1)
    return jsonify({"ok": True})


@vessel_bp.route('/api/volunteer/remove', methods=['POST'])
@require_vessel_auth
def api_volunteer_remove():
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can manage the volunteer pool."}), 403
    data = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400
    update_client_extended(g.tenant, student_id, is_volunteer=0)
    return jsonify({"ok": True})


@vessel_bp.route('/api/shift/admin-assign', methods=['POST'])
@require_vessel_auth
def api_shift_admin_assign():
    """Assign (or clear) a student on a volunteer shift.

    When a student_id is provided the shift status is set to 'requested' and
    a transactional email is dispatched notifying the student that a response
    is needed.  Passing student_id=null (or omitting it) clears the assignment
    without sending any email.

    Expects JSON: {shift_id, student_id}
    """
    data = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    student_id = (data.get('student_id') or '').strip() or None
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400
    ok = assign_shift(g.tenant, shift_id, student_id)
    if not ok:
        return jsonify({"ok": False, "error": "Shift not found."}), 404

    # -- Email notification (assignment only; not sent when clearing a shift) ---
    if student_id:
        try:
            from shared_backend.services.email_service import send_shift_assignment_email
            from vessel_engine.db import get_shifts

            # Fetch the student's contact details from the vessel roster
            student = get_client(g.tenant, student_id)

            # Locate the updated shift row (joined with show via get_student_shifts)
            shift_rows = get_student_shifts(g.tenant, student_id)
            shift_row  = next((s for s in shift_rows if s['id'] == shift_id), None)

            if student and shift_row and student.get('email'):
                vessel_config = get_tenant_config(g.tenant)
                # Build absolute profile URL so the student lands on the right page
                profile_url = request.host_url.rstrip('/') + '/profile'
                send_shift_assignment_email(
                    to_email     = student['email'],
                    student_name = student.get('full_name') or student.get('name', 'there'),
                    tenant_name  = g.tenant.get('name', 'BigYes Theatre'),
                    show_title   = shift_row.get('show_title', ''),
                    shift_role   = shift_row.get('role', ''),
                    show_date    = shift_row.get('date', ''),
                    show_time    = shift_row.get('time', ''),
                    profile_url  = profile_url,
                    vessel_config= vessel_config,
                )
        except Exception as exc:
            # Email failure must never block the assignment response
            import logging
            logging.getLogger(__name__).warning(
                "[api_shift_admin_assign] Email dispatch failed: %s", exc
            )

    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Person / Roster management
# ---------------------------------------------------------------------------

def _provision_platform_person(tenant: dict, full_name: str, email: str,
                               identity_type: str, raw_password: str | None) -> None:
    """Write persons + identities rows for a newly created vessel member.

    Skips silently if a persons row already exists for the email so the helper
    is safe to call re-entrantly (e.g. bulk upload after individual create).

    Args:
        tenant:        Active vessel dict (must contain vessel_slug).
        full_name:     Display name for the new person row.
        email:         Normalised e-mail (already stripped by the caller).
        identity_type: One of student / teacher / stage_manager.
        raw_password:  Plaintext passphrase or None; falls back to
                       VESSEL_INIT_PASSPHRASE env var when absent.
    """
    import os, uuid
    from database import open_platform_db as _pdb
    from datetime import datetime

    # Resolve and hash the password before opening the DB connection.
    plaintext = (raw_password or '').strip() or os.environ.get(
        'VESSEL_INIT_PASSPHRASE', 'change_me_on_first_login'
    )
    pw_hash = bcrypt.hashpw(plaintext.encode(), bcrypt.gensalt(rounds=12)).decode()

    vessel_slug = tenant.get('vessel_slug') or tenant.get('slug')
    now = datetime.utcnow().isoformat()
    db = _pdb()
    try:
        # persons — INSERT OR IGNORE preserves existing hash if account was
        # previously provisioned through another path (e.g. seed script).
        person_id = str(uuid.uuid4())
        db.execute(
            "INSERT OR IGNORE INTO persons "
            "(id, email, password_hash, full_name, role, is_active, created_at) "
            "VALUES (?, ?, ?, ?, 'tenant_user', 1, ?)",
            (person_id, email.lower(), pw_hash, full_name, now),
        )
        # Re-fetch to get the authoritative id (may differ when row already existed).
        row = db.execute(
            "SELECT id FROM persons WHERE LOWER(email) = LOWER(?)", (email,)
        ).fetchone()
        if not row:
            return
        person_id = row['id']

        # identities — INSERT OR IGNORE; no overwrite of existing grants.
        db.execute(
            "INSERT OR IGNORE INTO identities "
            "(id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at) "
            "VALUES (?, ?, ?, ?, 0, 0, ?)",
            (str(uuid.uuid4()), person_id, vessel_slug, identity_type, now),
        )
        db.commit()
    finally:
        db.close()


@vessel_bp.route('/api/person/create', methods=['POST'])
@require_vessel_auth
def api_person_create():
    """Create a new vessel member and provision their platform auth credentials.

    Writes atomically to three locations:
      1. {prefix}_clients (vessel DB) — member profile row.
      2. persons (platform DB)        — bcrypt-hashed login credentials.
      3. identities (platform DB)     — vessel-scoped role binding.

    Args (JSON body):
        name (str):     Full display name. Required.
        email (str):    Login e-mail. Required for platform auth.
        identity (str): student | teacher | stage_manager. Default: student.
        role_type (str): Patron | Company_Player | Mocatriz | Stage_Manager.
        password (str): Optional initial passphrase. Falls back to
                        VESSEL_INIT_PASSPHRASE env var.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({"ok": False, "error": "Name is required."}), 400
    email = (data.get('email') or '').strip() or None
    if not email:
        return jsonify({"ok": False, "error": "Email is required to provision login access."}), 400
    raw_pw = (data.get('password') or '').strip() or None
    identity = data.get('identity') or 'student'
    role_type = data.get('role_type') or 'Patron'
    if identity not in {'student', 'teacher', 'stage_manager'}:
        identity = 'student'

    # 1. Vessel client row (member profile).
    client_id = create_client(g.tenant, full_name=name, email=email)
    # must_change_password=1 forces the first-login change modal on next sign-in.
    update_client_extended(
        g.tenant, client_id,
        identity=identity,
        role_type=role_type,
        must_change_password=1,
    )

    # 2 & 3. Platform persons + identities rows so the member can log in.
    try:
        _provision_platform_person(g.tenant, name, email, identity, raw_pw)
    except Exception as exc:
        # Non-fatal: vessel row is committed; log and surface warning but don't
        # roll back the member creation.
        import traceback
        traceback.print_exc()
        user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                     if u['id'] == client_id), None)
        return jsonify({"ok": True, "user": user,
                        "warning": f"Member created but platform auth failed: {exc}"})

    user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                 if u['id'] == client_id), None)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_created',
               f'Created member {name} ({email}) as {identity}',
               request.remote_addr)
    return jsonify({"ok": True, "user": user})


@vessel_bp.route('/api/person/update-details', methods=['POST'])
@require_vessel_auth
def api_person_update_details():
    """Update name, bio, and (superadmin-only) email for a vessel member.

    Email changes are written to both the vessel {prefix}_clients row and the
    platform persons row so login credentials stay in sync.  Only callers
    whose email appears in _SUPERADMIN_EMAILS may mutate the email field;
    all other callers silently ignore an 'email' key in the payload.

    Args (JSON body):
        user_id / person_id (str): Vessel client row id.
        name  (str, optional): Display name.
        bio   (str, optional): Short bio.
        email (str, optional): New e-mail — honoured only for superadmin callers.
    """
    data = request.get_json(silent=True) or {}
    # Accept person_id (from admin.html) or user_id (legacy)
    user_id = (data.get('user_id') or data.get('person_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400

    # Determine whether the calling user has system-wide admin privileges.
    caller = getattr(g, 'current_person', None)
    caller_email = (caller['email'] if caller else '').lower()
    caller_is_superadmin = caller_email in {e.lower() for e in _SUPERADMIN_EMAILS}

    fields = {}
    if 'name' in data:
        fields['full_name'] = (data['name'] or '').strip()
    if 'bio' in data:
        fields['bio'] = (data['bio'] or '').strip()

    # Email mutation — superadmins only.  Update both vessel client row and the
    # platform persons row so the login credential stays in sync.
    new_email = None
    if 'email' in data and caller_is_superadmin:
        new_email = (data['email'] or '').strip().lower()
        if not new_email:
            return jsonify({"ok": False, "error": "email cannot be empty"}), 400
        fields['email'] = new_email

    update_client_extended(g.tenant, user_id, **fields)

    # Propagate email change to the platform persons table so login works.
    if new_email:
        from vessel_engine.db import _p, _db
        p_prefix, vdb = _p(g.tenant), _db(g.tenant)
        old_email_row = fetch_one(
            f"SELECT email FROM {p_prefix}_clients WHERE id = ?",
            (user_id,), db=vdb
        )
        # Fetch old email before commit; fall back to querying platform db by client id.
        old_email = (old_email_row['email'] if old_email_row else None) or new_email
        platform_db = get_platform_db()
        try:
            platform_db.execute(
                "UPDATE persons SET email = ? WHERE LOWER(email) = LOWER(?)",
                (new_email, old_email),
            )
            # Keep identities tenant binding consistent.
            platform_db.execute(
                "UPDATE identities SET person_id = ("
                "  SELECT id FROM persons WHERE LOWER(email) = LOWER(?)"
                ") WHERE person_id = ("
                "  SELECT id FROM persons WHERE LOWER(email) = LOWER(?)"
                ")",
                (new_email, old_email),
            )
            platform_db.commit()
        finally:
            platform_db.close()

    user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                 if u['id'] == user_id), None)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_updated',
               f'Updated details for {user["name"] if user else user_id}',
               request.remote_addr)
    return jsonify({
        "ok":    True,
        "name":  user['name']  if user else '',
        "bio":   user['bio']   if user else '',
        "email": user['email'] if user else '',
    })


@vessel_bp.route('/api/person/set-role', methods=['POST'])
@require_vessel_auth
def api_person_set_role():
    """Update a member's identity (student / teacher / stage_manager) and/or role_type.

    Writes to the vessel {prefix}_clients.identity column AND syncs the platform
    identities.identity_type so the login redirect (stage_manager → /performers)
    takes effect immediately without requiring the member to be deleted and re-added.

    Args (JSON body):
        user_id / person_id (str): Vessel client row id.
        identity  (str, optional): One of student | teacher | stage_manager.
        role_type (str, optional): Patron | Company_Player | Mocatriz | Stage_Manager.
    """
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or data.get('person_id') or '').strip()
    identity = (data.get('identity') or '').strip()
    role_type = (data.get('role_type') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    fields = {}
    if identity in {'student', 'teacher', 'stage_manager'}:
        fields['identity'] = identity
    if role_type:
        fields['role_type'] = role_type
    if fields:
        update_client_extended(g.tenant, user_id, **fields)

    # Sync identity_type in the platform identities table so auth routing
    # (e.g. stage_manager → /performers redirect) works without re-provisioning.
    if identity in {'student', 'teacher', 'stage_manager'}:
        from vessel_engine.db import _p, _db
        p_prefix, vdb = _p(g.tenant), _db(g.tenant)
        email_row = fetch_one(
            f"SELECT email FROM {p_prefix}_clients WHERE id = ?",
            (user_id,), db=vdb
        )
        if email_row and email_row.get('email'):
            platform_db = get_platform_db()
            try:
                platform_db.execute(
                    "UPDATE identities SET identity_type = ? "
                    "WHERE tenant_slug = ? AND person_id = ("
                    "  SELECT id FROM persons WHERE LOWER(email) = LOWER(?)"
                    ")",
                    (identity, g.tenant['vessel_slug'], email_row['email']),
                )
                platform_db.commit()
            finally:
                platform_db.close()

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_role_changed',
               f'Set member {user_id} → identity={identity or "—"} role_type={role_type or "—"}',
               request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/set-active', methods=['POST'])
@require_vessel_auth
def api_person_set_active():
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or data.get('person_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    is_active = 1 if data.get('is_active') else 0
    update_client_extended(g.tenant, user_id, is_active=is_active)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_active_changed',
               f'Member {user_id} set is_active={is_active}',
               request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/set-financial-access', methods=['POST'])
@require_owner_access
def api_person_set_financial_access():
    """Toggle can_view_finances for a staff member.

    Restricted to Vessel Owners only — platform proxy (KamiSama) is blocked
    upstream by require_vessel_auth inside require_owner_access.  The owner
    may always toggle this flag for any member regardless of the owner's own
    can_view_finances identity value (that self-referential lock is resolved
    in renderer.py and auth.py).

    Args (JSON body):
        user_id (str): Vessel client row id to update.
        can_view_finances (bool): Desired flag state.
    """
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    can_view = 1 if data.get('can_view_finances') else 0
    update_client_extended(g.tenant, user_id, can_view_finances=can_view)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/request-password-change', methods=['POST'])
@require_vessel_auth
def api_person_request_password_change():
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    update_client_extended(g.tenant, user_id, password_change_requested=1)
    return jsonify({"ok": True})


def _bulk_apply_password(email: str | None, raw_password: str) -> None:
    """Hash raw_password with bcrypt and persist it to the platform persons row for email.

    Args:
        email: Vessel member e-mail used to locate the platform identity record.
        raw_password: Plaintext passphrase supplied by the upload sheet or the
                      global initialization fallback.

    If no persons row exists for the given e-mail the hash is silently discarded —
    the platform account is provisioned separately and will receive its hash then.
    """
    if not email:
        return
    import os
    from database import open_platform_db as _pdb
    pw_hash = bcrypt.hashpw(raw_password.encode(), bcrypt.gensalt(rounds=12)).decode()
    db = _pdb()
    try:
        db.execute(
            "UPDATE persons SET password_hash = ? WHERE email = ?",
            (pw_hash, email),
        )
        db.commit()
    finally:
        db.close()


def _bulk_resolve_password(row: dict) -> tuple[str, bool]:
    """Extract the plaintext passphrase for a CSV/JSON upload row.

    Checks the optional ``passwords`` column (also accepted as ``password``).
    When the column is absent or blank, falls back to the vessel-wide
    initialization passphrase sourced from VESSEL_INIT_PASSPHRASE env var.

    Returns:
        (plaintext_password, was_custom)
        was_custom is True when the sheet provided an explicit value, which
        drives the must_change_password flag upstream.
    """
    import os
    raw = (
        row.get('passwords') or row.get('password') or
        row.get('Passwords') or row.get('Password') or ''
    ).strip()
    if raw:
        return raw, True
    # Fall back to the global initialization passphrase — operator-configured
    # via env so it never ships hard-coded in production.
    fallback = os.environ.get('VESSEL_INIT_PASSPHRASE', 'change_me_on_first_login')
    return fallback, False


@vessel_bp.route('/api/person/bulk-upload', methods=['POST'])
@require_vessel_auth
def api_person_bulk_upload():
    """Process a CSV/XLSX file upload or JSON array of people.

    Password handling (optional ``passwords`` column):
      - Present → bcrypt-hashed and written to persons.password_hash (if platform
        account exists), must_change_password = 1 set on the vessel client row.
      - Absent  → global VESSEL_INIT_PASSPHRASE applied with must_change_password = 1.
    """
    # JSON path (legacy)
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        rows = payload.get('people') or []
        created, skipped = [], []
        for row in rows:
            name = (row.get('name') or '').strip()
            if not name:
                skipped.append({"row": row, "reason": "Missing name"}); continue
            email = (row.get('email') or '').strip() or None

            # Collision detection: check for soft-deleted record
            client_id = None
            if email:
                revived_client_id = revive_soft_deleted_client(g.tenant, email)
                if revived_client_id:
                    client_id = revived_client_id
                    revive_soft_deleted_person(email, get_platform_db())

            # Create new if no soft-deleted record was revived
            if not client_id:
                try:
                    client_id = create_client(g.tenant, full_name=name, email=email)
                except sqlite3.IntegrityError:
                    # Secondary rescue: pre-scan may have missed a soft-deleted collision
                    # (e.g. expired restorable window still blocking the UNIQUE index).
                    # Attempt atomic purge + attribute overwrite before hard-skipping.
                    client_id = revive_and_overwrite_soft_deleted_client(
                        g.tenant, email, name,
                        row.get('role_type') or 'Patron',
                        row.get('identity') or 'student',
                    )
                    if client_id:
                        # Platform-level soft-delete flags cleared in lock-step.
                        revive_soft_deleted_person(email, get_platform_db())
                    else:
                        # Confirmed active collision with no revivable record.
                        skipped.append({"row": row, "reason": f"Email already exists: {email}"}); continue

            update_client_extended(g.tenant, client_id,
                                   full_name=name,
                                   identity=row.get('identity') or 'student',
                                   role_type=row.get('role_type') or 'Patron',
                                   is_active=1,
                                   must_change_password=1)
            raw_pw, _ = _bulk_resolve_password(row)
            _bulk_apply_password(email, raw_pw)
            user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                         if u['id'] == client_id), {"id": client_id, "name": name})
            created.append(user)
        return jsonify({"ok": True, "created": created, "skipped": skipped})

    # File upload path — accepts both .csv and .xlsx via parse_bulk_upload_file.
    f = request.files.get('file')
    if not f:
        return jsonify({"ok": False, "error": "No file provided."}), 400

    filename = (f.filename or "").lower()
    if not (filename.endswith(".csv") or filename.endswith(".xlsx")):
        return jsonify({
            "ok": False,
            "error": "Unsupported file type. Upload a .csv or .xlsx file.",
        }), 400

    import sqlite3

    created, skipped = [], []
    try:
        rows = list(parse_bulk_upload_file(f))
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Could not parse file: {exc}"}), 400

    for row in rows:
        # Canonical keys guaranteed by parser: name, email, role_type, identity, password
        name  = row["name"]
        email = row["email"] or None

        if not name:
            skipped.append({"row": row, "reason": "Missing name"})
            continue

        # Collision detection: check for soft-deleted record (vessel + platform level)
        client_id = None
        if email:
            revived_client_id = revive_soft_deleted_client(g.tenant, email)
            if revived_client_id:
                client_id = revived_client_id
                # Also revive at platform level
                revive_soft_deleted_person(email, get_platform_db())

        # Create new client if no soft-deleted record was revived
        if not client_id:
            try:
                client_id = create_client(g.tenant, full_name=name, email=email)
            except sqlite3.IntegrityError:
                # Secondary rescue: pre-scan may have missed a soft-deleted collision
                # (e.g. expired restorable window still holding the UNIQUE slot).
                # Run an atomic purge + attribute overwrite before committing to skip.
                if email:
                    client_id = revive_and_overwrite_soft_deleted_client(
                        g.tenant, email, name,
                        row["role_type"],
                        row["identity"],
                    )
                    if client_id:
                        # Mirror revival on the platform persons row in lock-step.
                        revive_soft_deleted_person(email, get_platform_db())
                if not client_id:
                    # Confirmed active-record collision — no soft-deleted row found.
                    skipped.append({"row": row, "reason": f"Email already exists: {email}"})
                    continue

        # Synchronize account state: force reset fields from CSV, set active, handle password
        update_client_extended(
            g.tenant, client_id,
            full_name=name,
            role_type=row["role_type"],
            identity=row["identity"],
            is_active=1,
            must_change_password=1,
        )

        # Route password through the existing resolver so the env-var
        # fallback fires when the sheet omits the passwords column.
        raw_pw, _ = _bulk_resolve_password(row)
        _bulk_apply_password(email, raw_pw)

        user = next(
            (u for u in get_clients_as_users(g.tenant, include_inactive=True)
             if u["id"] == client_id),
            {"id": client_id, "name": name},
        )
        created.append(user)

    return jsonify({"ok": True, "created": created, "skipped": skipped})


# ---------------------------------------------------------------------------
# API — Profile (self)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/profile/update-self', methods=['POST'])
@require_vessel_auth
def api_profile_update_self():
    from vessel_engine.db import _p, _db
    data = request.get_json(silent=True) or {}
    person = getattr(g, 'current_person', None)
    if not person:
        return jsonify({"ok": False, "error": "Not authenticated"}), 401
    # Map platform person to a client record if one exists
    client = next(
        (c for c in get_clients(g.tenant, include_inactive=True)
         if c.get('email') == person['email']),
        None,
    )
    if client:
        fields = {}
        # Accept full_name, name (legacy), or first_name + last_name (user config modal)
        if 'full_name' in data or 'name' in data:
            name_val = data.get('full_name') or data.get('name') or ''
            fields['full_name'] = name_val.strip()
        elif 'first_name' in data or 'last_name' in data:
            first = (data.get('first_name') or '').strip()
            last = (data.get('last_name') or '').strip()
            fields['full_name'] = f"{first} {last}".strip()
        if 'bio' in data:
            fields['bio'] = (data['bio'] or '').strip()
        if fields:
            update_client_extended(g.tenant, client['id'], **fields)

    # Update avatar/bio on the identity record (platform-level)
    if 'avatar' in data or 'bio' in data:
        from database import open_platform_db as _pdb
        db = _pdb()
        identity = g.current_identity
        if identity:
            updates, vals = [], []
            if 'avatar' in data:
                updates.append('avatar = ?'); vals.append((data['avatar'] or '').strip())
            if 'bio' in data and not client:
                updates.append('bio = ?'); vals.append((data['bio'] or '').strip())
            if updates:
                vals.append(identity['id'])
                db.execute(f"UPDATE identities SET {', '.join(updates)} WHERE id = ?", vals)
                db.commit()
        db.close()

    # Build the display name and initials for JS to update the UI
    full_name = ''
    if client:
        updated = fetch_one(
            f"SELECT full_name FROM {_p(g.tenant)}_clients WHERE id = ?",
            (client['id'],), db=_db(g.tenant)
        )
        full_name = updated['full_name'] if updated else client.get('full_name', '')
    if not full_name:
        full_name = g.current_person.get('full_name', '') or ''
    parts = full_name.split()
    initials = (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else (full_name[:2].upper() if full_name else '')
    avatar_raw = (g.current_identity or {}).get('avatar') or ''
    return jsonify({"ok": True, "name": full_name, "initials": initials, "avatar_url": avatar_raw or None})


@vessel_bp.route('/api/profile/upload-avatar', methods=['POST'])
@require_vessel_auth
def api_profile_upload_avatar():
    """Upload a profile photo to Supabase Storage and return the public URL.

    Accepts a multipart/form-data POST with a single ``avatar`` file field
    (JPEG or PNG, server-side limit: 3 MB).  Falls back gracefully with a
    descriptive error when Supabase env vars are not configured — the client
    can then store the base64 data URI locally instead.

    Returns:
        JSON {"ok": true, "url": "<public_url>"} on success.
        JSON {"ok": false, "error": "<reason>"} on failure.
    """
    from shared_backend.utils.supabase_storage import is_configured, upload_avatar

    if not is_configured():
        return jsonify({
            "ok":    False,
            "error": "Supabase storage is not configured on this server.",
            "fallback": "base64",
        }), 503

    file = request.files.get('avatar')
    if not file:
        return jsonify({"ok": False, "error": "No file provided."}), 400

    file_bytes = file.read()
    if len(file_bytes) > 3 * 1024 * 1024:
        return jsonify({"ok": False, "error": "File too large (max 3 MB)."}), 413

    content_type = file.mimetype or 'image/jpeg'
    if not content_type.startswith('image/'):
        return jsonify({"ok": False, "error": "Only image files are accepted."}), 415

    try:
        public_url = upload_avatar(file_bytes, content_type)
    except RuntimeError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 502

    return jsonify({"ok": True, "url": public_url})


@vessel_bp.route('/api/profile/change-password', methods=['POST'])
@require_vessel_auth
def api_profile_change_password():
    """Verify current password and update to new password in the platform persons table."""
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or data.get('current') or ''
    new_pw = (data.get('new_password') or data.get('new') or '').strip()

    if not current_pw or not new_pw:
        return jsonify({"ok": False, "error": "Both current and new password are required."}), 400
    if len(new_pw) < 8:
        return jsonify({"ok": False, "error": "New password must be at least 8 characters."}), 400

    person = g.current_person
    if not bcrypt.checkpw(current_pw.encode(), person['password_hash'].encode()):
        return jsonify({"ok": False, "error": "Current password is incorrect."}), 400

    new_hash = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt(rounds=12)).decode()

    from database import open_platform_db
    db = open_platform_db()
    db.execute("UPDATE persons SET password_hash = ? WHERE id = ?", (new_hash, person['id']))
    db.commit()
    db.close()

    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Classes
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/classes', methods=['GET'])
@require_vessel_auth
def api_classes_list():
    """Return classes list in the shape callboard.html and classes.html expect."""
    raw = get_classes(g.tenant, include_inactive=False)
    classes = [
        {
            "id":       c["id"],
            "title":    c["name"],
            "name":     c["name"],
            "schedule": f"{c.get('schedule_day','') or ''} {c.get('schedule_time','') or ''}".strip() or "TBD",
            "instructor": c.get("instructor") or "",
            "capacity": c.get("capacity") or 0,
            "is_active": bool(c.get("is_active", 1)),
        }
        for c in raw
    ]
    return jsonify({"ok": True, "classes": classes})


@vessel_bp.route('/api/class/create', methods=['POST'])
@require_vessel_auth
def api_class_create():
    """Create a new class and optionally assign it to a term.

    Accepts JSON: {title/name, instructor, schedule_day, schedule_time,
                   capacity, term_id (optional), fee (optional)}.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get('title') or data.get('name') or '').strip()
    if not name:
        return jsonify({"ok": False, "error": "Class name required."}), 400

    class_id = create_class(
        g.tenant, name,
        instructor=data.get('instructor') or None,
        schedule_day=data.get('schedule_day') or data.get('day') or None,
        schedule_time=data.get('schedule_time') or data.get('time') or None,
        capacity=int(data['capacity']) if data.get('capacity') else None,
    )

    # Assign to term if provided
    term_id = (data.get('term_id') or '').strip()
    if term_id:
        update_class(g.tenant, class_id, term_id=term_id)

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_created', f'Class "{name}" created', request.remote_addr)
    return jsonify({"ok": True, "class_id": class_id})


@vessel_bp.route('/api/class/enroll', methods=['POST'])
@require_vessel_auth
def api_class_enroll():
    from vessel_engine.db import _p, _db, _table_exists, fetch_one as _f1, execute as _ex
    data = request.get_json(silent=True) or {}
    class_id = (data.get('class_id') or '').strip()
    student_id = (data.get('student_id') or '').strip()
    if not class_id or not student_id:
        return jsonify({"ok": False, "error": "class_id and student_id required"}), 400
    import uuid as _uuid
    p, db = _p(g.tenant), _db(g.tenant)
    tbl = f'{p}_enrollments'
    if not _table_exists(db, tbl):
        return jsonify({"ok": False, "error": "Enrollments table not available"}), 500
    existing = _f1(f"SELECT id FROM {tbl} WHERE client_id = ? AND class_id = ?",
                   (student_id, class_id), db=db)
    if existing:
        return jsonify({"ok": True, "already_enrolled": True})
    enroll_id = str(_uuid.uuid4())
    _ex(f"INSERT INTO {tbl} (id, client_id, class_id) VALUES (?, ?, ?)",
        (enroll_id, student_id, class_id), db=db)
    cls = _f1(f"SELECT name FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    class_title = cls['name'] if cls else class_id
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_enrolled',
               f'Enrolled member {student_id} in "{class_title}"', request.remote_addr)
    return jsonify({"ok": True, "class_title": class_title})


@vessel_bp.route('/api/class/delete/<class_id>', methods=['POST'])
@require_vessel_auth
def api_class_delete(class_id):
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_deleted', f'Class {class_id} archived', request.remote_addr)
    update_class(g.tenant, class_id, is_active=0)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class/<class_id>/update', methods=['POST'])
@require_vessel_auth
def api_class_update(class_id):
    """Update editable class fields from the stage manager class panel."""
    data = request.get_json(silent=True) or {}
    fields = {}

    if 'capacity' in data:
        try:
            capacity = int(data.get('capacity') or 0)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Capacity must be a whole number."}), 400
        if capacity < 0:
            return jsonify({"ok": False, "error": "Capacity cannot be negative."}), 400
        fields['capacity'] = capacity

    if not fields:
        return jsonify({"ok": False, "error": "No editable fields supplied."}), 400

    update_class(g.tenant, class_id, **fields)
    return jsonify({"ok": True, **fields})


# ---------------------------------------------------------------------------
# API — Show finances & ticket tiers (stubs — returns empty data)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/<show_id>/finances', methods=['GET'])
@require_vessel_auth
def api_show_finances(show_id):
    return jsonify({"ok": True, "entries": [], "total": 0})


@vessel_bp.route('/api/show/<show_id>/finances/fee', methods=['POST'])
@require_vessel_auth
def api_show_finances_fee(show_id):
    import uuid as _uuid
    data = request.get_json(silent=True) or {}
    fee = {
        "id":         str(_uuid.uuid4()),
        "title":      (data.get('title') or '').strip(),
        "fee_amount": float(data.get('fee_amount') or 0),
    }
    return jsonify({"ok": True, "fee": fee})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers', methods=['GET'])
@require_vessel_auth
def api_show_ticket_tiers(show_id):
    return jsonify({"ok": True, "tiers": []})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers/add', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tiers_add(show_id):
    import uuid as _uuid
    data = request.get_json(silent=True) or {}
    tier = {
        "id":          str(_uuid.uuid4()),
        "label":       (data.get('label') or 'Standard').strip(),
        "price":       float(data.get('price') or 0),
        "capacity":    int(data.get('capacity') or 0),
        "sold":        0,
    }
    return jsonify({"ok": True, "tier": tier})


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/update', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_update(tier_id):
    return jsonify({"ok": True})


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/delete', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_delete(tier_id):
    return jsonify({"ok": True})


@vessel_bp.route('/api/finances/fee/delete/<fee_id>', methods=['POST'])
@require_vessel_auth
def api_finances_fee_delete(fee_id):
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Comms, Reports, Spontaneity (stubs)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/comms/send-blast', methods=['POST'])
@require_vessel_auth
def api_comms_send_blast():
    """Dispatch a callboard blast to the resolved recipient set.

    Expands the ``target_group`` value into a deduplicated set of recipient
    emails, writes one inbox message per recipient, then saves a single
    callboard_log record for the transmission log.

    Target resolution rules:
    - ``all_members``    → every active client regardless of identity
    - ``all_students``   → active clients with identity == 'student'
    - ``all_teachers``   → active clients with identity == 'teacher'
    - ``<class UUID>``   → all clients enrolled in that class (active only)
    - ``u<client UUID>`` → the single client whose id == target[1:]

    Expects JSON: {target_group, subject, message_body}.

    Returns:
        JSON with ok, status='yes_and', count (unique inboxes reached),
        log_id (callboard_log UUID), and a human message.
    """
    data    = request.get_json(silent=True) or {}
    target  = (data.get('target_group') or 'all_members').strip()
    subject = (data.get('subject')      or '').strip()
    body    = (data.get('message_body') or '').strip()

    if not subject or not body:
        return jsonify({"ok": False, "error": "subject and message_body required"}), 400

    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)

    # Phase 7.4s -- real enforcement of "only stage managers/owners/managers
    # get to message any student in any class". A teacher may only target
    # (a) one of their own classes, or (b) an individual student ('u<id>')
    # enrolled in one of their own classes. The broad 'all_members' /
    # 'all_students' / 'all_teachers' targets, another teacher's class, and
    # any other client outside their own rosters are all rejected here --
    # this runs regardless of what the compose UI offered, so it holds even
    # against a direct API call.
    identity_type = (g.current_identity.get('identity_type') or '').strip().lower()
    if identity_type == 'teacher':
        teacher_name = (g.current_person.get('full_name') or '').strip().lower()
        teacher_class_ids = {
            c['id'] for c in get_classes(g.tenant)
            if (c.get('instructor') or '').strip().lower() == teacher_name
        }
        if target in ('all_members', 'all_students', 'all_teachers'):
            return jsonify({"ok": False, "error": "Only stage managers can message every member."}), 403
        if target.startswith('u'):
            recipient_id = target[1:]
            roster_for_scope = get_clients_as_users(g.tenant, include_inactive=False)
            allowed_ids = {
                u['id'] for u in roster_for_scope
                if any(ec.get('id') in teacher_class_ids for ec in (u.get('enrolled_classes') or []))
            }
            if recipient_id not in allowed_ids:
                return jsonify({"ok": False, "error": "That person isn't enrolled in one of your classes."}), 403
        elif target not in teacher_class_ids:
            return jsonify({"ok": False, "error": "That class isn't yours to message."}), 403

    # ── Resolve recipient emails from target ──────────────────────────────
    recipient_emails: set[str] = set()

    if target.startswith('u'):
        # Individual client: strip the 'u' prefix to get the UUID
        client_id = target[1:]
        row = fetch_one(
            f"SELECT email FROM {p}_clients WHERE id = ? AND is_active = 1",
            (client_id,), db=db,
        )
        if row and row['email']:
            recipient_emails.add(row['email'])
    elif target in ('all_members', 'all_students', 'all_teachers'):
        identity_filter = {
            'all_members':  None,
            'all_students': 'student',
            'all_teachers': 'teacher',
        }[target]
        sql    = f"SELECT email FROM {p}_clients WHERE is_active = 1"
        params: tuple = ()
        if identity_filter:
            sql   += " AND identity = ?"
            params = (identity_filter,)
        rows = fetch_all(sql, params, db=db)
        for row in rows:
            if row['email']:
                recipient_emails.add(row['email'])
    else:
        # Assume it's a class UUID — expand to enrolled active students
        enrolled = fetch_all(
            f"SELECT c.email FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1",
            (target,), db=db,
        )
        if enrolled:
            for row in enrolled:
                if row['email']:
                    recipient_emails.add(row['email'])
        else:
            # Fall back: treat as unknown target → all members
            rows = fetch_all(
                f"SELECT email FROM {p}_clients WHERE is_active = 1", (), db=db
            )
            for row in rows:
                if row['email']:
                    recipient_emails.add(row['email'])

    if not recipient_emails:
        return jsonify({"ok": False, "error": "No valid recipients found for that target."}), 400

    # ── Deliver to each inbox ─────────────────────────────────────────────
    sender    = g.current_person
    s_email   = sender['email']
    s_name    = sender.get('full_name') or 'Stage Manager'
    delivered = 0
    for email in recipient_emails:
        try:
            send_inbox_message(
                g.tenant,
                sender_email=s_email,
                sender_name=s_name,
                recipient_email=email,
                subject=subject,
                body=body,
            )
            delivered += 1
        except Exception:
            current_app.logger.exception(
                f"[callboard blast] Failed to deliver to {email}"
            )

    # ── Save transmission log ─────────────────────────────────────────────
    identity = g.current_identity.get('identity', 'stage_manager') if g.current_identity else 'stage_manager'
    log_id = save_callboard_log(
        g.tenant,
        sender_email=s_email,
        sender_name=s_name,
        sender_identity=identity,
        target_group=target,
        recipient_count=delivered,
        subject=subject,
        body=body,
        status='sent' if delivered > 0 else 'failed',
    )

    ae, an, ar = _actor()
    log_action(
        g.tenant, ae, an, ar, 'comms_blast_sent',
        f'Callboard blast "{subject}" to "{target}" — {delivered} inbox(es) reached',
        request.remote_addr,
    )

    return jsonify({
        "ok":      True,
        "status":  "yes_and",
        "count":   delivered,
        "log_id":  log_id,
        "message": f"Dispatched to {delivered} inbox{'es' if delivered != 1 else ''}.",
    })


@vessel_bp.route('/api/backstage/reports/export', methods=['POST'])
@require_vessel_auth
def api_backstage_reports_export():
    return jsonify({"ok": False, "error": "Export not yet configured — set up Google Drive credentials in Inscribe Runes to enable this."})


@vessel_bp.route('/api/backstage/scenes/save', methods=['POST'])
@require_vessel_auth
def api_backstage_scenes_save():
    import uuid as _uuid
    data = request.get_json(silent=True) or {}
    scene = {
        "id":          str(_uuid.uuid4()),
        "performer_a": data.get('performer_a', ''),
        "performer_b": data.get('performer_b', ''),
        "location":    data.get('location', ''),
        "style":       data.get('style', ''),
        "constraint":  data.get('constraint', ''),
    }
    return jsonify({"ok": True, "scene": scene})


@vessel_bp.route('/api/spontaneity/pool/add', methods=['POST'])
@require_vessel_auth
def api_spontaneity_pool_add():
    import uuid as _uuid
    data = request.get_json(silent=True) or {}
    item = {
        "id":        str(_uuid.uuid4()),
        "content":   (data.get('content') or '').strip(),
        "pool_type": data.get('pool_type') or 'locations',
    }
    return jsonify({"ok": True, "item": item})


# ---------------------------------------------------------------------------
# API — Attendance (JSON endpoint for ensemble_room.html)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/attendance', methods=['POST'])
@require_vessel_auth
def api_attendance_mark():
    """Mark attendance for a student in a class; award points on present/late."""
    data = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    class_id = (data.get('class_id') or '').strip() or None
    status = (data.get('status') or 'present').strip()

    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400

    if status in ('present', 'late'):
        record_attendance(g.tenant, student_id, class_id=class_id, notes=status)

    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)
    row = fetch_one(f"SELECT points, full_name FROM {p}_clients WHERE id = ?", (student_id,), db=db)
    new_balance = row['points'] if row else 0
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'attendance_marked',
               f'{row["full_name"] if row else student_id} marked {status}'
               + (f' in class {class_id}' if class_id else ''),
               request.remote_addr)
    return jsonify({"ok": True, "new_balance": new_balance})


# ---------------------------------------------------------------------------
# API — Inbox
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/inbox/messages', methods=['GET'])
@require_vessel_auth
def api_inbox_messages():
    """Return inbox messages for the current logged-in user."""
    person = g.current_person
    if not person:
        return jsonify({"ok": False, "notifications": []})
    messages = get_inbox_messages(g.tenant, person['email'])
    notifications = [
        {
            'id':           m['id'],
            'subject':      m['subject'],
            'body':         m['body'],
            'sender_name':  m['sender_name'],
            'sender_email': m['sender_email'],
            'is_read':      bool(m['is_read']),
            'created_at':        m['created_at'],
            'recipient_email':   m.get('recipient_email', ''),
            'recipient_name':    m.get('recipient_name', ''),
            'is_sent':           bool(m.get('_is_sent', False)),
            'replies':      [
                {
                    'sender_name': r['sender_name'],
                    'body':        r['body'],
                    'created_at':  r['created_at'],
                }
                for r in (m.get('replies') or [])
            ],
        }
        for m in messages
    ]
    return jsonify({"ok": True, "notifications": notifications})


@vessel_bp.route('/api/inbox/unread-count', methods=['GET'])
@require_vessel_auth
def api_inbox_unread_count():
    """Return the number of unread inbox messages for the current user.

    Cheaper than fetching full messages — used for background badge polling.

    Returns:
        JSON {ok, count} where count is the number of unread received messages.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "count": 0})
    count = get_inbox_unread_count(g.tenant, person['email'])
    return jsonify({"ok": True, "count": count})


@vessel_bp.route('/api/inbox/reply', methods=['POST'])
@require_vessel_auth
def api_inbox_reply():
    """Append a reply to an inbox thread."""
    data = request.get_json(silent=True) or {}
    message_id = (data.get('notification_id') or '').strip()
    body = (data.get('body') or '').strip()
    if not message_id or not body:
        return jsonify({"ok": False, "error": "notification_id and body required"}), 400
    person = g.current_person
    sender_name  = person.get('full_name', 'Unknown') if person else 'Unknown'
    sender_email = person.get('email', '') if person else ''
    add_inbox_reply(g.tenant, message_id, sender_email, sender_name, body)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Comms log
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/comms/mark-read', methods=['POST'])
@require_vessel_auth
def api_comms_mark_read():
    """Mark an inbox message as read."""
    data = request.get_json(silent=True) or {}
    message_id = (data.get('notification_id') or '').strip()
    if message_id:
        mark_inbox_message_read(g.tenant, message_id)
    return jsonify({"ok": True})


@vessel_bp.route('/api/comms/log/<log_id>', methods=['GET'])
@require_vessel_auth
def api_comms_log_detail(log_id):
    """Return a single callboard transmission log entry with per-recipient thread data.

    Calls get_callboard_log_detail which joins against {p}_inbox to collect
    read/reply state for every inbox row spawned by this blast.

    Returns:
        JSON with ok and log (all callboard_log columns + threads list).
    """
    log = get_callboard_log_detail(g.tenant, log_id)
    if not log:
        return jsonify({"ok": False, "error": "Log entry not found."}), 404
    return jsonify({"ok": True, "log": log})


@vessel_bp.route('/api/comms/inbox-activity', methods=['GET'])
@require_vessel_auth
def api_comms_inbox_activity():
    """Return all inbox messages across the vessel for SM oversight.

    Only accessible to stage managers and owners. Returns metadata rows
    only — body is excluded for privacy. Used by the Callboard
    'All Inbox Activity' tab.

    Returns:
        JSON with ok and messages list (id, sender, recipient, subject,
        is_read, sender_identity, created_at).
    """
    _id = g.current_identity or {}
    _real_type = getattr(g, 'original_identity_type', _id.get('identity_type', ''))
    if not (_id.get('is_owner') or _real_type == 'stage_manager' or _id.get('can_view_finances')):
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    messages = get_inbox_activity(g.tenant, limit=300)
    return jsonify({"ok": True, "messages": messages})


@vessel_bp.route('/api/comms/email-log', methods=['GET'])
@require_vessel_auth
def api_comms_email_log():
    """Return the external email send history (Resend / SMTP).

    Restricted to stage managers and owners.

    Returns:
        JSON with ok and logs list (all email_log columns).
    """
    _id = g.current_identity or {}
    _real_type = getattr(g, 'original_identity_type', _id.get('identity_type', ''))
    if not (_id.get('is_owner') or _real_type == 'stage_manager' or _id.get('can_view_finances')):
        return jsonify({"ok": False, "error": "Forbidden"}), 403
    logs = get_email_logs(g.tenant, limit=200)
    return jsonify({"ok": True, "logs": logs})


@vessel_bp.route('/api/comms/email-templates', methods=['GET'])
@require_vessel_auth
def api_comms_email_templates_list():
    """Return all saved email templates for the vessel.

    Returns:
        JSON with ok and templates list (all email_templates columns).
    """
    templates = get_email_templates(g.tenant)
    return jsonify({"ok": True, "templates": templates})


@vessel_bp.route('/api/comms/email-templates/save', methods=['POST'])
@require_vessel_auth
def api_comms_email_templates_save():
    """Create or update an email template by slug.

    Expects JSON: {slug, name, subject, html_body, preview_text (opt),
                   is_active (opt), template_id (opt — forces update of
                   that specific row even if slug changed)}.

    Returns:
        JSON with ok and template_id of the created/updated row.
    """
    data         = request.get_json(silent=True) or {}
    slug         = (data.get('slug')         or '').strip()
    name         = (data.get('name')         or '').strip()
    subject      = (data.get('subject')      or '').strip()
    html_body    = (data.get('html_body')    or '').strip()
    preview_text = (data.get('preview_text') or '').strip()
    is_active    = bool(data.get('is_active', True))
    template_id  = (data.get('template_id')  or '').strip() or None

    if not slug or not name or not subject:
        return jsonify({"ok": False, "error": "slug, name, and subject required"}), 400

    tid = upsert_email_template(
        g.tenant,
        slug=slug,
        name=name,
        subject=subject,
        html_body=html_body,
        preview_text=preview_text,
        is_active=is_active,
        template_id=template_id,
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'email_template_saved',
               f'Email template "{name}" (slug: {slug}) saved', request.remote_addr)
    return jsonify({"ok": True, "template_id": tid})


# ---------------------------------------------------------------------------
# API — Profile (forced password change)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/profile/forced-password-change', methods=['POST'])
@require_vessel_auth
def api_profile_forced_password_change():
    """Handle the first-login forced password change."""
    data = request.get_json(silent=True) or {}
    new_password = (data.get('password') or '').strip()
    if not new_password or len(new_password) < 8:
        return jsonify({"ok": False, "error": "Password must be at least 8 characters."}), 400

    person = g.current_person
    new_hash = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt(rounds=12)).decode()

    from database import open_platform_db
    db = open_platform_db()
    db.execute(
        "UPDATE persons SET password_hash = ? WHERE id = ?",
        (new_hash, person['id'])
    )
    db.commit()
    db.close()

    from vessel_engine.db import _p, _db as _vdb
    from vessel_engine.db import execute as _vexec
    p, vdb = _p(g.tenant), _vdb(g.tenant)
    try:
        _vexec(
            f"UPDATE {p}_clients SET must_change_password = 0 WHERE email = ?",
            (person['email'],), db=vdb
        )
    except Exception:
        pass

    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Reports
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/reports/seasonal-trends', methods=['GET'])
@require_vessel_auth
def api_reports_seasonal_trends():
    """Return seasonal enrollment/revenue trends.
    reports.html reads: monthly_attendance[], monthly_show_utilization[],
    day_of_week_attendance{}, total_shows_analysed, total_attendance_records.
    """
    return jsonify({
        "ok": True,
        "monthly_attendance":          [],
        "monthly_show_utilization":    [],
        "day_of_week_attendance":      {},
        "total_shows_analysed":        0,
        "total_attendance_records":    0,
    })


@vessel_bp.route('/api/reports/show-efficiency', methods=['GET'])
@require_vessel_auth
def api_reports_show_efficiency():
    """Return show efficiency metrics.
    reports.html reads: shows[] (each with title, date, tickets_sold, capacity, etc.)
    """
    all_shows = get_shows(g.tenant)
    shows = [
        {
            "id":           s["id"],
            "title":        s["title"],
            "date":         s.get("date") or "",
            "tickets_sold": s.get("tickets_sold") or 0,
            "capacity":     s.get("capacity") or 0,
            "revenue":      float(s.get("revenue_override") or 0),
            "fill_rate":    round((s.get("tickets_sold") or 0) / max(s.get("capacity") or 1, 1) * 100, 1),
        }
        for s in all_shows
    ]
    return jsonify({"ok": True, "shows": shows})


@vessel_bp.route('/api/reports/top-spenders', methods=['GET'])
@require_vessel_auth
def api_reports_top_spenders():
    """Return top-spender list.
    reports.html reads: students[] (each with name, email, total, points, etc.)
    """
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
    """Return volunteer participation metrics.
    reports.html reads: volunteers[], role_shortage_analysis[], total_volunteers.
    """
    all_shifts = get_shifts(g.tenant)
    all_users = get_clients_as_users(g.tenant)
    vols = [u for u in all_users if u.get('is_volunteer')]
    claimed = sum(1 for s in all_shifts if s.get('student_id'))
    total_shifts = len(all_shifts)
    open_shifts = total_shifts - claimed
    role_shortage = []
    if open_shifts > 0:
        role_shortage.append({"role": "Open Shifts", "shortage": open_shifts})
    return jsonify({
        "ok": True,
        "volunteers":             [{"id": u["id"], "name": u["name"], "shifts_claimed": 0} for u in vols],
        "role_shortage_analysis": role_shortage,
        "total_volunteers":       len(vols),
    })


# ---------------------------------------------------------------------------
# API — Class management (assign teacher, unenroll, class finances)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/class/assign-teacher', methods=['POST'])
@require_vessel_auth
def api_class_assign_teacher():
    """Assign an instructor to a class."""
    data = request.get_json(silent=True) or {}
    class_id = (data.get('class_id') or '').strip()
    teacher_id = (data.get('teacher_id') or '').strip()
    if not class_id or not teacher_id:
        return jsonify({"ok": False, "error": "class_id and teacher_id required"}), 400

    from vessel_engine.db import _p, _db, execute as _vexec
    p, db = _p(g.tenant), _db(g.tenant)
    teacher = fetch_one(f"SELECT full_name FROM {p}_clients WHERE id = ?", (teacher_id,), db=db)
    teacher_name = teacher['full_name'] if teacher else ''
    _vexec(f"UPDATE {p}_classes SET instructor = ? WHERE id = ?", (teacher_name, class_id), db=db)
    return jsonify({"ok": True, "teacher_name": teacher_name})


@vessel_bp.route('/api/classes/unenroll', methods=['POST'])
@require_vessel_auth
def api_classes_unenroll():
    """Remove a student from a class enrollment."""
    data = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip()
    class_id = (data.get('class_id') or '').strip()
    if not user_id or not class_id:
        return jsonify({"ok": False, "error": "user_id and class_id required"}), 400

    from vessel_engine.db import _p, _db, execute as _vexec, fetch_one as _f1
    p, db = _p(g.tenant), _db(g.tenant)
    cls = _f1(f"SELECT name FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    _vexec(
        f"DELETE FROM {p}_enrollments WHERE client_id = ? AND class_id = ?",
        (user_id, class_id), db=db
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_unenrolled',
               f'Removed member {user_id} from "{cls["name"] if cls else class_id}"',
               request.remote_addr)
    return jsonify({"ok": True, "warnings": []})


@vessel_bp.route('/api/class/<class_id>/finances', methods=['GET'])
@require_vessel_auth
def api_class_finances(class_id):
    """Return expense fees recorded against a class (stub — no class_id column on wealth_tapestry)."""
    return jsonify({"ok": True, "fees": []})


@vessel_bp.route('/api/class/<class_id>/finances/fee', methods=['POST'])
@require_vessel_auth
def api_class_finances_fee(class_id):
    """Add an expense fee to a class (stub — returns placeholder fee object)."""
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    fee_amount = float(data.get('fee_amount') or 0)
    if not title:
        return jsonify({"ok": False, "error": "title required"}), 400
    import uuid as _uuid
    fee = {"id": str(_uuid.uuid4()), "title": title, "fee_amount": fee_amount}
    return jsonify({"ok": True, "fee": fee})


# ---------------------------------------------------------------------------
# API — Volunteer shift claim / drop
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/shift/claim', methods=['POST'])
@require_vessel_auth
def api_shift_claim():
    """Claim an open volunteer shift (stage manager / owner only).

    Volunteer shifts can only be assigned by a stage manager. Self-service claim
    by students is disabled; use /api/shift/admin-assign instead.
    """
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can assign volunteer shifts."}), 403

    data = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    student_id = (data.get('student_id') or '').strip() or None
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400

    from vessel_engine.db import _p, _db, execute as _vexec
    p, db = _p(g.tenant), _db(g.tenant)

    ok = assign_shift(g.tenant, shift_id, student_id)
    new_balance = 0
    if ok:
        update_client_extended(g.tenant, student_id, points=None)
        row = fetch_one(f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?", (student_id,), db=db)
        current = row['pts'] if row else 0
        new_balance = current + 20
        _vexec(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (new_balance, student_id), db=db)
    else:
        row = fetch_one(f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?", (student_id,), db=db) if student_id else None
        new_balance = row['pts'] if row else 0
    return jsonify({"ok": ok, "new_balance": new_balance})


@vessel_bp.route('/api/shift/drop', methods=['POST'])
@require_vessel_auth
def api_shift_drop():
    """Drop (unclaim) a volunteer shift (stage manager / owner only).

    Volunteer shifts can only be cleared by a stage manager. Self-service drop
    by students is disabled; use /api/shift/admin-assign with student_id=null instead.
    """
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can unassign volunteer shifts."}), 403

    from vessel_engine.db import _p, _db, execute as _vexec
    data = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    if not shift_id:
        return jsonify({"ok": False, "error": "shift_id required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    # Deduct points from whichever student was assigned to the shift (if any)
    shift_row = fetch_one(
        f"SELECT student_id FROM {p}_volunteer_shifts WHERE id = ?",
        (shift_id,), db=db
    )
    dropped_student_id = shift_row['student_id'] if shift_row else None
    ok = assign_shift(g.tenant, shift_id, None)
    new_balance = 0
    if dropped_student_id and ok:
        row = fetch_one(f"SELECT COALESCE(points,0) AS pts FROM {p}_clients WHERE id = ?",
                        (dropped_student_id,), db=db)
        new_balance = max(0, (row['pts'] if row else 0) - 20)
        _vexec(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (new_balance, dropped_student_id), db=db)
    return jsonify({"ok": ok, "new_balance": new_balance})


@vessel_bp.route('/api/shift/respond', methods=['POST'])
@require_vessel_auth
def api_shift_respond():
    """Student accepts or declines a requested volunteer shift assignment.

    Expects JSON: {shift_id, status: 'accepted'|'declined'}.
    """
    data = request.get_json(silent=True) or {}
    shift_id = (data.get('shift_id') or '').strip()
    status = (data.get('status') or '').strip()
    if not shift_id or status not in ('accepted', 'declined'):
        return jsonify({"ok": False, "error": "shift_id and status (accepted|declined) required"}), 400

    person = g.current_person
    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT id, COALESCE(points,0) AS pts FROM {p}_clients WHERE email = ?",
                       (person['email'],), db=db)
    if not client:
        return jsonify({"ok": False, "error": "No client record found."}), 400

    ok = respond_shift(g.tenant, shift_id, client['id'], status)
    if not ok:
        return jsonify({"ok": False, "error": "Shift not found, not assigned to you, or not in requested status."}), 400

    new_balance = client['pts']
    # Award points on accept
    if status == 'accepted':
        new_balance = client['pts'] + 20
        from vessel_engine.db import execute as _vexec
        _vexec(f"UPDATE {p}_clients SET points = ? WHERE id = ?", (new_balance, client['id']), db=db)

    return jsonify({"ok": True, "new_balance": new_balance, "status": status})


@vessel_bp.route('/api/shift/my-shifts', methods=['GET'])
@require_vessel_auth
def api_shift_my_shifts():
    """Return all shifts assigned to the current student (requested + accepted)."""
    person = g.current_person
    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT id FROM {p}_clients WHERE email = ?",
                       (person['email'],), db=db)
    if not client:
        return jsonify({"ok": True, "shifts": []})
    shifts = get_student_shifts(g.tenant, client['id'])
    return jsonify({"ok": True, "shifts": shifts})


# ---------------------------------------------------------------------------
# API — Challenge system (BigYes)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/challenge/pending', methods=['GET'])
@require_vessel_auth
def api_challenge_pending():
    """Return pending challenges for the current user.

    Optional query param: class_id — filters to a specific class.
    Lazy-resolves any expired unresolved challenges before returning.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "challenges": []})
    class_id = (request.args.get('class_id') or '').strip()
    challenges = get_pending_challenges(
        g.tenant,
        student_email=person['email'],
        class_id=class_id,
    )
    return jsonify({"ok": True, "challenges": challenges})


@vessel_bp.route('/api/challenge/post', methods=['POST'])
@require_vessel_auth
def api_challenge_post():
    """Post a new challenge (teacher/stage manager only).

    Expects JSON: {title, description, class_id, points (optional, default 20)}.
    """
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    description = (data.get('description') or '').strip()
    class_id = (data.get('class_id') or '').strip()
    if not title:
        return jsonify({"ok": False, "error": "title required"}), 400
    points = int(data.get('points', 20))
    person = g.current_person
    ch_id = post_challenge(
        g.tenant, title, description,
        posted_by=person['email'],
        posted_by_name=person.get('full_name', 'Teacher'),
        points=points,
        class_id=class_id,
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_posted',
               f'Challenge "{title}" posted ({points} pts)', request.remote_addr)
    return jsonify({"ok": True, "challenge_id": ch_id})


@vessel_bp.route('/api/challenge/accept', methods=['POST'])
@require_vessel_auth
def api_challenge_accept():
    """Accept a challenge — start the 30s response timer.

    Expects JSON: {challenge_id}.
    Returns seconds_left for the timer.
    """
    from vessel_engine.db import _p, _db
    data = request.get_json(silent=True) or {}
    challenge_id = (data.get('challenge_id') or '').strip()
    if not challenge_id:
        return jsonify({"ok": False, "error": "challenge_id required"}), 400

    person = g.current_person
    client = fetch_one(
        f"SELECT full_name FROM {_p(g.tenant)}_clients WHERE email = ?",
        (person['email'],), db=_db(g.tenant)
    )
    student_name = client['full_name'] if client else person.get('full_name', 'Student')

    ok = accept_challenge(g.tenant, challenge_id, person['email'], student_name)
    if not ok:
        return jsonify({"ok": False, "error": "Challenge not found, already accepted, or resolved."}), 400

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_accepted',
               f'{student_name} accepted challenge {challenge_id}', request.remote_addr)
    return jsonify({"ok": True, "seconds_left": 30})


@vessel_bp.route('/api/challenge/submit', methods=['POST'])
@require_vessel_auth
def api_challenge_submit():
    """Submit a response for an accepted challenge (within 30s window).

    Expects JSON: {challenge_id, response_text}.
    """
    from vessel_engine.db import _p, _db
    data = request.get_json(silent=True) or {}
    challenge_id = (data.get('challenge_id') or '').strip()
    response_text = (data.get('response_text') or '').strip()

    if not challenge_id or not response_text:
        return jsonify({'ok': False, 'error': 'challenge_id and response_text required'}), 400

    person = g.current_person
    client = fetch_one(
        f"SELECT full_name FROM {_p(g.tenant)}_clients WHERE email = ?",
        (person['email'],), db=_db(g.tenant)
    )
    student_name = client['full_name'] if client else person.get('full_name', 'Student')

    ok = submit_challenge_response(g.tenant, challenge_id, person['email'], student_name, response_text)
    if not ok:
        return jsonify({"ok": False, "error": "Not accepted, already responded, or response window expired (30s)"}), 400

    # Check and award trophies after submitting challenge response
    _check_and_award_trophies(g.tenant, person['email'])

    ae, an, ar = _actor()
    # response_text intentionally excluded — private creative content, not logged per GDPR minimisation
    log_action(g.tenant, ae, an, ar, 'challenge_submitted',
               f'{student_name} submitted response to challenge {challenge_id}', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/challenge/responses/<challenge_id>', methods=['GET'])
@require_vessel_auth
def api_challenge_get_responses(challenge_id):
    """Return all responses for a challenge, with rating info."""
    responses = get_challenge_responses(g.tenant, challenge_id)
    return jsonify({"ok": True, "responses": responses})


@vessel_bp.route('/api/challenge/rate', methods=['POST'])
@require_vessel_auth
def api_challenge_rate():
    """Rate (favorite) a challenge response.

    Expects JSON: {challenge_id, response_id, is_favorite (optional, default True)}.
    """
    data = request.get_json(silent=True) or {}
    challenge_id = (data.get('challenge_id') or '').strip()
    response_id = (data.get('response_id') or '').strip()
    is_favorite = data.get('is_favorite', True)

    if not challenge_id or not response_id:
        return jsonify({"ok": False, "error": "challenge_id and response_id required"}), 400

    person = g.current_person
    ok = rate_challenge_response(g.tenant, challenge_id, person['email'], response_id, bool(is_favorite))
    return jsonify({"ok": ok})


@vessel_bp.route('/api/challenge/resolve/<challenge_id>', methods=['POST'])
@require_vessel_auth
def api_challenge_resolve(challenge_id):
    """Manually trigger resolving a challenge (finds winner by most favorites).

    Only works if 48h have passed since creation.
    """
    result = resolve_challenge_winner(g.tenant, challenge_id)
    if not result:
        return jsonify({"ok": False, "error": "Cannot resolve yet or no responses"}), 400

    # Check and award trophies for the winner
    _check_and_award_trophies(g.tenant, result['winner_email'])

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_resolved',
               f'Challenge {challenge_id} resolved — winner: {result.get("winner_name", result["winner_email"])}',
               request.remote_addr)
    return jsonify({"ok": True, "winner": result})


@vessel_bp.route('/api/challenge/debug', methods=['GET'])
@require_vessel_auth
def api_challenge_debug():
    """Diagnostic endpoint: dump raw challenge table state for debugging."""
    from vessel_engine.db import _p, _db
    from datetime import datetime, timezone

    p, db = _p(g.tenant), _db(g.tenant)

    # Check schema
    cols = [row[1] for row in db.execute(f"PRAGMA table_info({p}_challenges)")]

    now = datetime.now(timezone.utc).isoformat(timespec='seconds')

    # All challenges
    all_rows = db.execute(
        f"SELECT id, title, class_id, expires_at, is_resolved, created_at "
        f"FROM {p}_challenges ORDER BY created_at DESC LIMIT 10"
    ).fetchall()

    # Live challenges (the actual filter)
    try:
        live = db.execute(
            f"SELECT id, title, class_id, expires_at, is_resolved "
            f"FROM {p}_challenges "
            f"WHERE is_resolved = 0 AND expires_at > ? "
            f"ORDER BY created_at DESC",
            (now,)
        ).fetchall()
    except Exception as e:
        live = [{"error": str(e)}]

    return jsonify({
        "ok": True,
        "now": now,
        "person_email": g.current_person.get("email", "") if g.current_person else "",
        "columns": cols,
        "all_count": len(all_rows),
        "all": [dict(r) for r in all_rows],
        "live_count": len(live),
        "live": [dict(r) if hasattr(r, 'keys') else r for r in live],
    })


@vessel_bp.route('/api/challenge/deploy', methods=['POST'])
@require_vessel_auth
def api_challenge_deploy():
    """Deploy (post) a challenge to a class from the ensemble room.

    Expects JSON: {prompt (or title), class_id, points (optional, default 20)}.
    Returns: {ok, challenge_id, prompt}.
    """
    data = request.get_json(silent=True) or {}
    title = (data.get('prompt') or data.get('title') or '').strip()
    description = title  # description mirrors prompt for challenges
    class_id = (data.get('class_id') or '').strip()
    if not title:
        return jsonify({'ok': False, 'error': 'prompt required'}), 400
    if not class_id:
        return jsonify({'ok': False, 'error': 'class_id required'}), 400
    points = int(data.get('points', 20))
    person = g.current_person
    ch_id = post_challenge(
        g.tenant, title, description,
        posted_by=person['email'],
        posted_by_name=person.get('full_name', 'Teacher'),
        points=points,
        class_id=class_id,
    )
    return jsonify({'ok': True, 'challenge_id': ch_id, 'prompt': title})


@vessel_bp.route('/api/challenge/close/<challenge_id>', methods=['POST'])
@require_vessel_auth
def api_challenge_close(challenge_id):
    """Teacher manually closes a challenge.

    Marks is_resolved=1, is_active=0. Automatically resolves winner if possible.
    """
    # Try to resolve winner first
    result = resolve_challenge_winner(g.tenant, challenge_id)
    if result:
        _check_and_award_trophies(g.tenant, result['winner_email'])
        return jsonify({"ok": True, "winner": result})
    # No responses or can't resolve — just close it
    ok = close_challenge(g.tenant, challenge_id)
    return jsonify({"ok": True, "closed": ok})


@vessel_bp.route('/api/challenge/delete/<challenge_id>', methods=['POST'])
@require_vessel_auth
def api_challenge_delete(challenge_id):
    """Teacher deletes a challenge and all associated data."""
    ok = delete_challenge(g.tenant, challenge_id)
    return jsonify({"ok": ok})


# ---------------------------------------------------------------------------
# API — Trophy / Achievement System (BigYes)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/trophies', methods=['GET'])
@require_vessel_auth
def api_trophies():
    """Return all trophies for the current student."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "trophies": []})
    # Award any newly earned trophies first
    _check_and_award_trophies(g.tenant, person['email'])
    trophies = get_student_trophies(g.tenant, person['email'])
    return jsonify({"ok": True, "trophies": trophies})


@vessel_bp.route('/api/trophies/all', methods=['GET'])
@require_vessel_auth
def api_trophies_all():
    """Return all trophy definitions with earned counts."""
    all_trophies = get_all_trophies(g.tenant)
    return jsonify({"ok": True, "trophies": all_trophies})


# ---------------------------------------------------------------------------
# API — Student Messaging (BigYes)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/student/contacts', methods=['GET'])
@require_vessel_auth
def api_student_contacts():
    """Return list of people the current user can message (teachers + students)."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "teachers": [], "students": []})
    _caller_email = person.get('email', '')
    _caller_is_superadmin = _caller_email in _SUPERADMIN_EMAILS
    _caller_identity = (g.current_identity or {}).get('identity_type', 'student')
    contacts = get_students_for_messaging(
        g.tenant, _caller_email,
        hidden_emails=None if _caller_is_superadmin else _SUPERADMIN_EMAILS,
        classmates_only=(_caller_identity == 'student'),
    )
    return jsonify({"ok": True, **contacts})


@vessel_bp.route('/api/student/message/send', methods=['POST'])
@require_vessel_auth
def api_student_message_send():
    """Send a message from the current user to another student/teacher.

    Expects JSON: {recipient_email, subject, body}.
    """
    data = request.get_json(silent=True) or {}
    recipient_email = (data.get('recipient_email') or '').strip()
    subject = (data.get('subject') or '').strip()
    body = (data.get('body') or '').strip()

    if not recipient_email or not subject or not body:
        return jsonify({"ok": False, "error": "recipient_email, subject, and body required"}), 400

    person = g.current_person
    msg_id = send_student_message(
        g.tenant,
        sender_email=person['email'],
        sender_name=person.get('full_name', 'Student'),
        recipient_email=recipient_email,
        subject=subject,
        body=body,
    )
    # Log metadata only — body excluded per GDPR data minimisation
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'message_sent',
               f'Sent inbox message to {recipient_email} — subject: "{subject}"',
               request.remote_addr)
    return jsonify({"ok": True, "message_id": msg_id})


@vessel_bp.route('/api/admin/message/send', methods=['POST'])
@require_vessel_auth
def api_admin_message_send():
    """Send a direct in-app message from the admin to a single client by client ID.

    Used by the Scrying Pool mail modal when targeting an individual person
    (``target_group`` is a client UUID, not a group keyword).  Writes directly
    into the tenant inbox table so the recipient sees it immediately.

    Expects JSON: {recipient_id, subject, message_body}.

    Returns:
        JSON with ok, status='yes_and', count=1 on success.
    """
    data = request.get_json(silent=True) or {}
    recipient_id  = (data.get('recipient_id')  or '').strip()
    subject       = (data.get('subject')       or '').strip()
    body          = (data.get('message_body')  or '').strip()

    if not recipient_id or not subject or not body:
        return jsonify({"ok": False, "error": "recipient_id, subject, and message_body required"}), 400

    # _p/_db are from vessel_engine.db; fetch_one + send_inbox_message
    # are already imported at module level — no inline imports needed.
    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)

    # Look up the recipient to get their email address
    row = fetch_one(
        f"SELECT full_name, email FROM {p}_clients WHERE id = ?",
        (recipient_id,), db=db
    )
    if not row:
        return jsonify({"ok": False, "error": "Recipient not found"}), 404

    sender = g.current_person
    send_inbox_message(
        g.tenant,
        sender_email=sender['email'],
        sender_name=sender.get('full_name', 'Admin'),
        recipient_email=row['email'],
        subject=subject,
        body=body,
    )
    # Log metadata only — body excluded per GDPR data minimisation
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'admin_message_sent',
               f'Admin message to {row["full_name"] or row["email"]} — subject: "{subject}"',
               request.remote_addr)
    return jsonify({
        "ok":      True,
        "status":  "yes_and",
        "count":   1,
        "message": f"Message delivered to {row['full_name'] or row['email']}.",
    })


@vessel_bp.route('/api/student/messages/sent', methods=['GET'])
@require_vessel_auth
def api_student_messages_sent():
    """Return messages sent by the current user."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "messages": []})
    messages = get_sent_messages(g.tenant, person['email'])
    return jsonify({"ok": True, "messages": messages})


@vessel_bp.route('/api/class/<class_id>/students')
@require_vessel_auth
def api_class_students(class_id):
    """Return the list of students currently enrolled in a class.

    Response: {ok, students: [{id, name, initials, pts, streak, tint, email, identity}]}
    """
    all_clients = get_clients_as_users(g.tenant)
    # Hide owner/superadmin ghost rows from student-facing class rosters so
    # owners enrolled for challenge/class access don't leak to classmates.
    person = getattr(g, 'current_person', None)
    person_email = (person['email'] if person else '') or ''
    is_superadmin = person_email in _SUPERADMIN_EMAILS
    if not is_superadmin:
        all_clients = [c for c in all_clients if c.get('email') not in _SUPERADMIN_EMAILS]

    students = []
    for client in all_clients:
        for ec in client.get('enrolled_classes', []):
            if ec['id'] == class_id:
                students.append({
                    'id':       client['id'],
                    'name':     client['name'],
                    'initials': client['initials'],
                    'pts':      client.get('points', 0),
                    'streak':   0,
                    'tint':     client['tint'],
                    'email':    client.get('email', ''),
                    'identity': client.get('identity', 'student'),
                })
                break
    return jsonify({'ok': True, 'students': students})


@vessel_bp.route('/api/class/<class_id>/responses')
@require_vessel_auth
def api_class_challenge_responses(class_id):
    """Return the most recent active challenge + its responses for a class.

    Response: {ok, challenge: {...}|null, responses: [{student_name, response_text, submitted_at}]}
    """
    from vessel_engine.db import _p, _db
    from database import fetch_all as _fa
    p, db = _p(g.tenant), _db(g.tenant)

    # Ensure tables exist before querying — delegate to the canonical
    # schema helper so all columns (is_resolved, winner_email, etc.) are
    # present regardless of which route touches the table first.
    from vessel_engine.db import _ensure_challenge_schema
    _ensure_challenge_schema(g.tenant)

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    challenges = _fa(
        f"SELECT * FROM {p}_challenges "
        f"WHERE class_id = ? AND is_resolved = 0 AND expires_at > ? "
        f"ORDER BY created_at DESC LIMIT 1",
        (class_id, now), db=db,
    )
    if not challenges:
        return jsonify({'ok': True, 'challenge': None, 'responses': []})

    ch = dict(challenges[0])
    # Join against challenge_responses (student_email stored directly — no FK to clients)
    responses = _fa(
        f"SELECT r.id, r.student_email, r.student_name, r.response_text, r.created_at AS submitted_at "
        f"FROM {p}_challenge_responses r "
        f"WHERE r.challenge_id = ? ORDER BY r.created_at DESC",
        (ch['id'],), db=db,
    )
    return jsonify({'ok': True, 'challenge': ch,
                    'responses': [dict(r) for r in responses]})


# ---------------------------------------------------------------------------
# API — Teacher messaging, Terms, Spontaneity pool (GET/DELETE)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/teacher/message', methods=['POST'])
@require_vessel_auth
def api_teacher_message():
    """Send in-app messages to selected targets via inbox infrastructure.

    Called by the Ensemble Room message drawer (``sendTeacherMessage()``).
    Each target may be a student client UUID or class UUID.  Class targets are
    expanded to all enrolled students; duplicate recipients are collapsed so no
    one gets the same message twice.

    Expects JSON: {targets: [string], subject: string, body: string}.

    Returns:
        JSON with ok, sent (unique recipients), targets (raw input count).
    """
    data = request.get_json(silent=True) or {}
    target_ids  = data.get('targets') or []
    subject     = (data.get('subject') or '').strip()
    body        = (data.get('body')    or '').strip()

    if not target_ids or not subject or not body:
        return jsonify({"ok": False, "error": "targets, subject, and body required"}), 400

    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)
    sender = g.current_person

    # Resolve target IDs to unique recipient emails.  Class-type targets expand
    # to all enrolled students; student-type targets resolve 1:1.
    recipient_emails: set[str] = set()
    unique_ids = list(dict.fromkeys(target_ids))  # preserve order, drop dups
    for tid in unique_ids:
        # Check if this is a class → expand to all enrolled students
        enrolled = fetch_all(
            f"SELECT c.email FROM {p}_enrollments e "
            f"JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE e.class_id = ? AND c.is_active = 1",
            (tid,), db=db
        )
        if enrolled:
            for row in enrolled:
                if row['email']:
                    recipient_emails.add(row['email'])
            continue

        # Not a class — treat as individual student UUID
        row = fetch_one(
            f"SELECT email FROM {p}_clients WHERE id = ? AND is_active = 1",
            (tid,), db=db
        )
        if row and row.get('email'):
            recipient_emails.add(row['email'])

    if not recipient_emails:
        return jsonify({"ok": False, "error": "No valid recipients found"}), 400

    sent = 0
    for email in recipient_emails:
        try:
            send_inbox_message(
                g.tenant,
                sender_email=sender['email'],
                sender_name=sender.get('full_name', 'Teacher'),
                recipient_email=email,
                subject=subject,
                body=body,
            )
            sent += 1
        except Exception:
            current_app.logger.exception(
                f"Failed to inbox-deliver message to {email}"
            )

    return jsonify({
        "ok":      True,
        "sent":    sent,
        "targets": len(target_ids),
        "message": f"Message delivered to {sent} recipient{'s' if sent != 1 else ''}.",
    })


@vessel_bp.route('/api/terms/update', methods=['POST'])
@require_vessel_auth
def api_terms_update():
    """Save start/end dates for a term card.

    Expects JSON: {term_id, start_date (YYYY-MM-DD), end_date (YYYY-MM-DD)}.
    """
    data       = request.get_json(silent=True) or {}
    term_id    = (data.get('term_id')    or '').strip()
    start_date = (data.get('start_date') or '').strip()
    end_date   = (data.get('end_date')   or '').strip()

    if not term_id or not start_date or not end_date:
        return jsonify({"ok": False, "error": "term_id, start_date and end_date required"}), 400
    if start_date >= end_date:
        return jsonify({"ok": False, "error": "start_date must be before end_date"}), 400

    found = upsert_term(g.tenant, term_id, start_date, end_date)
    if not found:
        return jsonify({"ok": False, "error": "Term not found"}), 404
    return jsonify({"ok": True, "term_id": term_id, "start_date": start_date, "end_date": end_date})


@vessel_bp.route('/api/spontaneity/pool/<pool_id>', methods=['GET', 'PUT', 'DELETE'])
@require_vessel_auth
def api_spontaneity_pool_item(pool_id):
    # pylint: disable=unused-argument
    """Get, update, or delete a single spontaneity pool item (stub)."""
    if request.method == 'DELETE':
        return jsonify({"ok": True})
    if request.method == 'PUT':
        return jsonify({"ok": True})
    return jsonify({"ok": True, "item": None})


# ---------------------------------------------------------------------------
# API — Privacy / GDPR data export
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/privacy/export')
@require_vessel_auth
def api_privacy_export():
    """Return all personal data for the current user as a downloadable JSON file."""
    from vessel_engine.db import _p, _db
    from database import fetch_all

    person = g.current_person
    p, db = _p(g.tenant), _db(g.tenant)

    client = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    enrollments = []
    attendance_log = []
    if client:
        enrollments = fetch_all(
            f"SELECT c.name, c.schedule_day, c.schedule_time "
            f"FROM {p}_enrollments e JOIN {p}_classes c ON c.id = e.class_id "
            f"WHERE e.client_id = ?",
            (client['id'],), db=db
        )
        attendance_log = fetch_all(
            f"SELECT cl.name AS class_name, a.checked_in_at "
            f"FROM {p}_attendance a LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
            f"WHERE a.client_id = ? ORDER BY a.checked_in_at DESC",
            (client['id'],), db=db
        )

    payload = {
        "export_date": __import__('datetime').datetime.utcnow().isoformat() + 'Z',
        "account": {
            "email": person['email'],
            "full_name": person['full_name'],
            "created_at": person.get('created_at', ''),
        },
        "profile": dict(client) if client else {},
        "enrolled_classes": [dict(r) for r in enrollments],
        "attendance_log": [dict(r) for r in attendance_log],
    }

    return Response(
        json.dumps(payload, indent=2),
        mimetype='application/json',
        headers={'Content-Disposition': 'attachment; filename="my-bigyes-data.json"'},
    )
