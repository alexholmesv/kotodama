"""vessel_engine/routes/schedule.py — Classes, schedule, attendance, belt system, terms.

Covers:
  - /classes (alias /schedule)            — class list + calendar
  - /classes/new, /classes/<id>           — create / edit
  - /attendance                           — gym attendance log
  - /belt_system, /belt_system/history, /belt_system/promote  — dojo archetype
  - /api/classes                          — JSON class list
  - /api/class/create                     — create class
  - /api/class/delete/<id>                — soft-delete
  - /api/class/<id>/update                — patch capacity
  - /api/class/assign-teacher             — assign instructor
  - /api/class/<id>/students              — enrolled students list
  - /api/class/<id>/responses             — latest challenge + responses
  - /api/class/<id>/finances[/fee]        — stub finance endpoints
  - /api/show/<id>/finances[/fee]         — stub show finance endpoints
  - /api/show/<id>/ticket-tiers[/add]     — stub ticket tiers
  - /api/finances/fee/delete/<id>         — stub fee delete
  - /api/attendance                       — JSON attendance mark (ensemble_room)
  - /api/backstage/sync-classes           — scraper sync
  - /api/backstage/reports/export         — export stub
  - /api/backstage/scenes/save            — scene library stub
  - /api/shows/sync-booking               — sync sold-out status
  - /api/spontaneity/pool/add             — spontaneity stub
"""

import json

from flask import abort, current_app, g, jsonify, redirect, request, url_for

from database import fetch_one, fetch_all
from vessel_engine.attendance_access import attendance_refusal, is_attendance_staff
from vessel_engine.auth import require_vessel_auth, require_sm_access
from vessel_engine.context import get_superadmin_emails, is_superadmin_email
from vessel_engine.db import (
    create_class,
    get_attendance,
    get_attendance_for_class,
    get_attendance_stats,
    get_belt_distribution,
    get_belt_promotions,
    get_class,
    get_classes,
    get_clients,
    get_clients_as_users,
    get_enrolled_members_for_class,
    get_schedule_by_day,
    get_terms,
    log_action,
    record_attendance,
    record_promotion,
    seed_default_terms,
    update_class,
)
from vessel_engine.db.session_rsvps import (
    confirmation, get_last_sync, get_next_sessions, get_session_rsvps, get_sessions_by_class,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor
from vessel_engine.teaching import teaches
from vessel_engine.staff_roles import ROSTER_TYPES
from vessel_engine.vessel_clock import vessel_today


# ---------------------------------------------------------------------------
# Page routes — Classes / Schedule
# ---------------------------------------------------------------------------

@vessel_bp.route('/classes')
@vessel_bp.route('/schedule')
@require_vessel_auth
def classes():
    """Render the Classes & Cohorts view with calendar, sessions, and term management.

    Supports week view (default) and month view via ?view=month.
    Navigation: ?week_start=YYYY-MM-DD or ?month_start=YYYY-MM-DD.
    """
    from datetime import date as _date, timedelta as _td, datetime as _dt

    archetype   = g.tenant['elemental_affinity']
    template    = 'schedule.html' if archetype == 'dojo' else 'classes.html'
    raw_classes = get_classes(g.tenant, include_inactive=True)
    schedule    = get_schedule_by_day(g.tenant)

    all_users    = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ROSTER_TYPES]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']

    # enrollment map: class_id → enrolled users
    enroll_map: dict = {}
    for u in all_users:
        for ec in u.get('enrolled_classes', []):
            enroll_map.setdefault(ec['id'], []).append(u)

    def _shape_class(c: dict) -> dict:
        enrolled   = enroll_map.get(c['id'], [])
        instructor = c.get('instructor') or '—'
        teacher    = next((t for t in all_teachers if t['name'] == instructor), None)
        day        = c.get('schedule_day') or ''
        time       = c.get('schedule_time') or ''
        return {
            **c,
            'title':          c.get('name', ''),
            'schedule':       f"{day} {time}".strip(),
            'teacher_name':   instructor,
            'teacher_id':     teacher['id'] if teacher else '',
            'enrolled_count': len(enrolled),
            'students': [
                {'id': u['id'], 'name': u['name'],
                 'yes_and_points': u.get('points', 0),
                 'role_type': u.get('role_type', 'Patron')}
                for u in enrolled
            ],
            'fee': c.get('fee') or '',
        }

    shaped         = [_shape_class(c) for c in raw_classes]
    active_classes = [c for c in shaped if c.get('is_active', 1)]
    past_classes   = [c for c in shaped if not c.get('is_active', 1)]
    total_enrolled = sum(c['enrolled_count'] for c in shaped)

    seed_default_terms(g.tenant)
    terms = get_terms(g.tenant)

    today     = _date.today()
    view_mode = request.args.get('view', 'week')

    day_names  = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    short_names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

    # Externally synced sessions (Meetup): RSVP counts per class+date, next session per class.
    rsvp_map = get_session_rsvps(g.tenant, (today - _td(days=366)).isoformat(),
                                 (today + _td(days=366)).isoformat())
    next_map = get_next_sessions(g.tenant, today.isoformat())
    sess_map = get_sessions_by_class(g.tenant, today.isoformat())
    for c in shaped:
        c['sessions'] = sess_map.get(c['id'], [])
        ns = next_map.get(c['id'])
        c['next_session'] = ({**ns, 'confirm': confirmation(ns['rsvp'], c.get('min_attendees'))}
                             if ns else None)

    def _decorate(sessions: list, iso: str) -> list:
        """Copy the weekly pattern for one date, adding that date's synced RSVP/cancel state."""
        out = []
        for s in sessions:
            info = rsvp_map.get((s.get('class_id'), iso))
            conf = confirmation(info['rsvp'], s.get('min')) if info else None
            out.append({**s, 'date': iso, 'rsvp': info['rsvp'] if info else None,
                        'cancelled': bool(info and info['status'] == 'cancelled'),
                        'confirmed': bool(conf and conf['confirmed'])})
        return out

    sessions_by_day: dict = {d: [] for d in day_names}
    for cls in active_classes:
        day = cls.get('schedule_day') or ''
        if day in sessions_by_day:
            sessions_by_day[day].append({
                'class_id': cls.get('id'),
                'min':   cls.get('min_attendees'),
                'title': cls.get('title', cls.get('name', '')),
                'time':  cls.get('schedule_time') or '—',
                'count': cls.get('enrolled_count', 0),
            })

    if view_mode == 'month':
        month_start_str = request.args.get('month_start')
        try:
            month_start = _dt.fromisoformat(month_start_str).date() if month_start_str else today.replace(day=1)
        except (ValueError, TypeError):
            month_start = today.replace(day=1)

        if month_start.month == 12:
            next_month  = month_start.replace(year=month_start.year + 1, month=1, day=1)
            month_end   = next_month - _td(days=1)
            prev_month  = month_start.replace(day=1) - _td(days=1)
        else:
            next_month  = (month_start.replace(day=1) + _td(days=32)).replace(day=1)
            month_end   = next_month - _td(days=1)
            prev_month  = month_start.replace(day=1) - _td(days=1)

        month_weeks  = []
        current_date = month_start.replace(day=1)
        current_date = current_date - _td(days=current_date.weekday())  # back to Monday

        while len(month_weeks) < 6:
            week = []
            for _ in range(7):
                in_month = month_start.month == current_date.month
                week.append({
                    'label':    str(current_date.day),
                    'is_today': current_date == today,
                    'in_month': in_month,
                    'iso':      current_date.isoformat(),
                    'sessions': _decorate(sessions_by_day.get(day_names[current_date.weekday()], []), current_date.isoformat()) if in_month else [],
                })
                current_date += _td(days=1)
            month_weeks.append(week)
            if current_date > month_end:
                break

        cal_ctx = {
            'view_mode':        'month',
            'month_weeks':      month_weeks,
            'month_label':      month_start.strftime('%B %Y'),
            'prev_month_start': prev_month.replace(day=1).isoformat(),
            'next_month_start': next_month.isoformat(),
        }
    else:
        week_start_str = request.args.get('week_start')
        try:
            target_date = _dt.fromisoformat(week_start_str).date() if week_start_str else today
        except (ValueError, TypeError):
            target_date = today

        week_start = target_date - _td(days=target_date.weekday())
        week_end   = week_start + _td(days=6)

        calendar_days = [
            {
                'full':     full,
                'short':    short,
                'label':    (week_start + _td(days=i)).strftime('%-d %b'),
                'iso':      (week_start + _td(days=i)).isoformat(),
                'is_today': (week_start + _td(days=i)) == today,
                'sessions': _decorate(sessions_by_day.get(full, []), (week_start + _td(days=i)).isoformat()),
            }
            for i, (full, short) in enumerate(zip(day_names, short_names))
        ]

        cal_ctx = {
            'view_mode':          'week',
            'calendar_days':      calendar_days,
            'week_label':         f"{week_start.strftime('%d %b')} – {week_end.strftime('%d %b')}",
            'prev_week':          (week_start - _td(days=7)).isoformat(),
            'next_week':          (week_start + _td(days=7)).isoformat(),
            'week_start_monday':  week_start.isoformat(),
        }

    cal_ctx.update({
        'last_synced':       get_last_sync(g.tenant),
        # Capacity may be NULL (e.g. Meetup classes without a ticket limit): only count classes that have one.
        'open_spots':        sum(max((c.get('capacity') or 0) - c['enrolled_count'], 0) for c in active_classes),
        'classes':           shaped,
        'active_classes':    active_classes,
        'future_classes':    [],
        'past_classes':      past_classes,
        'schedule_by_day':   schedule,
        'all_students_json': json.dumps([
            {'id': u['id'], 'name': u['name'], 'identity': u['identity']}
            for u in all_students
        ]),
        'all_teachers_json': json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        # classes_json: minimal per-class field set for the ImprovazApp
        # Edit Class slide-over to populate its form client-side without a
        # second round-trip (added 2026-11-08, alongside that feature).
        'classes_json': json.dumps([
            {
                'id':            c['id'],
                'name':          c.get('name') or c.get('title') or '',
                'instructor':    c.get('instructor') or '',
                'schedule_day':  c.get('schedule_day') or '',
                'schedule_time': c.get('schedule_time') or '',
                'capacity':      c.get('capacity') or '',
                'min_attendees': c.get('min_attendees') or 6,
                'is_active':     1 if c.get('is_active', 1) else 0,
            }
            for c in shaped
        ]),
        'total_enrolled':    total_enrolled,
        'terms':             terms,
        'terms_json':        json.dumps([dict(t) for t in terms]),
        'active_page':       'classes',
        'today':             today,
    })

    return render_vessel_template(template, **cal_ctx)


@vessel_bp.route('/classes/new', methods=['GET', 'POST'])
@vessel_bp.route('/schedule/new', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-16: was any signed-in user, students included
def class_new():
    """Create a new class/schedule entry."""
    from flask import flash
    archetype = g.tenant['elemental_affinity']
    template  = 'schedule.html' if archetype == 'dojo' else 'classes.html'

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

    all_classes  = get_classes(g.tenant)
    schedule     = get_schedule_by_day(g.tenant)
    all_users    = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ROSTER_TYPES]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']
    return render_vessel_template(
        template, classes=all_classes, schedule_by_day=schedule,
        all_students_json=json.dumps([{'id': u['id'], 'name': u['name'], 'identity': u['identity']} for u in all_students]),
        all_teachers_json=json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        total_enrolled=sum(len(u.get('enrolled_classes', [])) for u in all_users),
        active_page='classes', form_mode='new',
    )


@vessel_bp.route('/classes/<class_id>', methods=['GET', 'POST'])
@vessel_bp.route('/schedule/<class_id>', methods=['GET', 'POST'])
@require_vessel_auth
def class_edit(class_id):
    """Edit or deactivate a class."""
    from flask import flash
    archetype = g.tenant['elemental_affinity']
    template  = 'schedule.html' if archetype == 'dojo' else 'classes.html'
    cls       = get_class(g.tenant, class_id)
    if not cls:
        abort(404)

    if request.method == 'POST':
        capacity_raw = request.form.get('capacity', '').strip()
        try:
            capacity = int(capacity_raw) if capacity_raw else 0
        except ValueError:
            capacity = 0
        fields = {
            'name':          request.form.get('name', '').strip(),
            'instructor':    request.form.get('instructor', '').strip() or None,
            'schedule_day':  request.form.get('schedule_day', '').strip() or None,
            'schedule_time': request.form.get('schedule_time', '').strip() or None,
            'capacity':      capacity,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        if fields['name']:
            update_class(g.tenant, class_id, **fields)
            flash('Class updated.', 'success')
        return redirect(url_for('vessel.classes'))

    all_classes  = get_classes(g.tenant)
    schedule     = get_schedule_by_day(g.tenant)
    all_users    = get_clients_as_users(g.tenant)
    all_students = [u for u in all_users if u['identity'] in ROSTER_TYPES]
    all_teachers = [u for u in all_users if u['identity'] == 'teacher']
    return render_vessel_template(
        template, classes=all_classes, schedule_by_day=schedule,
        all_students_json=json.dumps([{'id': u['id'], 'name': u['name'], 'identity': u['identity']} for u in all_students]),
        all_teachers_json=json.dumps([{'id': u['id'], 'name': u['name']} for u in all_teachers]),
        total_enrolled=sum(len(u.get('enrolled_classes', [])) for u in all_users),
        active_page='classes', form_mode='edit', editing=cls,
    )


# ---------------------------------------------------------------------------
# Page routes — Attendance (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/attendance', methods=['GET', 'POST'])
@require_vessel_auth
def attendance():
    """Render the attendance log and handle check-in submissions.

    Teachers are scoped to their own classes and the students enrolled in
    them -- real server-side enforcement (not just UI narrowing), so a
    teacher can't see or record attendance for another teacher's roster
    even via a direct POST or ?class_id= on the URL. Stage managers/owners/
    managers are unrestricted (allowed_member_ids stays None).
    """
    from flask import flash
    if not is_attendance_staff():
        abort(403)
    all_members = get_clients(g.tenant, include_inactive=False)
    all_classes = get_classes(g.tenant)

    identity_type = (g.current_identity.get('identity_type') or '').strip().lower()
    allowed_member_ids = None  # None == no restriction (stage_manager/owner/manager)
    allowed_class_ids = None
    if identity_type == 'teacher':
        all_classes = [c for c in all_classes if teaches(c, g.current_person, g.current_identity)]
        allowed_class_ids = {c['id'] for c in all_classes}
        roster_for_scope = get_clients_as_users(g.tenant, include_inactive=False)
        allowed_member_ids = {
            u['id'] for u in roster_for_scope
            if any(ec.get('id') in allowed_class_ids for ec in (u.get('enrolled_classes') or []))
        }
        all_members = [m for m in all_members if m['id'] in allowed_member_ids]

    if request.method == 'POST':
        client_id = request.form.get('client_id', '').strip()
        class_id  = request.form.get('class_id', '').strip() or None
        notes     = request.form.get('notes', '').strip() or None
        bulk_ids  = request.form.get('bulk_client_ids', '').strip()

        if allowed_class_ids is not None and class_id and class_id not in allowed_class_ids:
            flash("That class isn't yours to record attendance for.", 'error')
            return redirect(url_for('vessel.attendance'))

        if bulk_ids:
            ids = [x.strip() for x in bulk_ids.split(',') if x.strip()]
            if allowed_member_ids is not None:
                ids = [i for i in ids if i in allowed_member_ids]
            for cid in ids:
                record_attendance(g.tenant, cid, class_id=class_id, notes=notes)
            flash(f'{len(ids)} check-in(s) recorded.', 'success')
        elif client_id:
            if allowed_member_ids is not None and client_id not in allowed_member_ids:
                flash("That person isn't enrolled in one of your classes.", 'error')
                return redirect(url_for('vessel.attendance'))
            record_attendance(g.tenant, client_id, class_id=class_id, notes=notes)
            flash('Attendance recorded.', 'success')
        else:
            flash('Member is required.', 'error')
        return redirect(url_for('vessel.attendance'))

    selected_class_id = request.args.get('class_id', '').strip() or None
    if allowed_class_ids is not None and selected_class_id and selected_class_id not in allowed_class_ids:
        selected_class_id = None

    logs      = get_attendance(g.tenant, limit=200)
    att_stats = get_attendance_stats(g.tenant)

    if allowed_member_ids is not None:
        logs = [
            l for l in logs
            if l.get('client_id') in allowed_member_ids or l.get('class_id') in allowed_class_ids
        ]

    enrolled_for_class = []
    class_logs         = []
    if selected_class_id:
        enrolled_for_class = get_enrolled_members_for_class(g.tenant, selected_class_id)
        class_logs         = get_attendance_for_class(g.tenant, selected_class_id, limit=50)
        if allowed_member_ids is not None:
            enrolled_for_class = [m for m in enrolled_for_class if m.get('id') in allowed_member_ids]

    return render_vessel_template(
        'attendance.html', members=all_members, classes=all_classes, logs=logs,
        att_stats=att_stats, selected_class_id=selected_class_id,
        enrolled_for_class=enrolled_for_class, class_logs=class_logs,
        active_page='attendance',
    )


# ---------------------------------------------------------------------------
# Page routes — Belt system (dojo archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/belt_system')
@require_vessel_auth
def belt_system():
    """Render the belt promotion overview."""
    belt_order  = ['White', 'Yellow', 'Orange', 'Green', 'Blue', 'Purple', 'Brown', 'Red', 'Black']
    belt_colors = {
        'White': '#d1d5db', 'Yellow': '#eab308', 'Orange': '#f97316',
        'Green': '#22c55e', 'Blue': '#3b82f6', 'Purple': '#a855f7',
        'Brown': '#92400e', 'Red': '#ef4444',   'Black': '#1f2937',
    }
    return render_vessel_template(
        'belt_system.html',
        promotions=get_belt_promotions(g.tenant),
        belt_counts=get_belt_distribution(g.tenant),
        belt_colors=belt_colors,
        members_by_belt={},
        active_page='belt_system',
    )


@vessel_bp.route('/belt_system/history')
@require_vessel_auth
def belt_history():
    """Render the full promotion history."""
    return render_vessel_template(
        'belt_system.html',
        promotions=get_belt_promotions(g.tenant, limit=500),
        show_history=True,
        clients=[],
        belt_distribution=[],
        active_page='belt_system',
    )


@vessel_bp.route('/belt_system/promote', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-16: was any signed-in user, students included
def belt_promote():
    """Record a belt promotion."""
    from flask import flash

    belt_borders = {
        'White': '#d1d5db', 'Yellow': '#eab308', 'Orange': '#f97316',
        'Green': '#22c55e', 'Blue': '#3b82f6', 'Purple': '#a855f7',
        'Brown': '#92400e', 'Red': '#ef4444',   'Black': '#111827',
    }
    belt_colors = {
        'White': '#f9fafb', 'Yellow': '#fef9c3', 'Orange': '#ffedd5',
        'Green': '#dcfce7', 'Blue': '#dbeafe',   'Purple': '#f3e8ff',
        'Brown': '#fef3c7', 'Red': '#fee2e2',    'Black': '#1f2937',
    }

    if request.method == 'POST':
        client_id  = request.form.get('client_id', '').strip()
        to_belt    = request.form.get('to_belt', '').strip()
        instructor = request.form.get('instructor', '').strip() or None
        notes      = request.form.get('notes', '').strip() or None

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

    return render_vessel_template(
        'belt_system.html',
        promotions=get_belt_promotions(g.tenant),
        belt_counts=get_belt_distribution(g.tenant),
        belt_colors=belt_colors,
        members_by_belt={},
        members=get_clients(g.tenant),
        active_page='belt_system',
        form_mode='promote',
    )


# ---------------------------------------------------------------------------
# API — Classes
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/classes', methods=['GET'])
@require_vessel_auth
def api_classes_list():
    """Return active classes in the shape callboard.html and classes.html expect."""
    raw = get_classes(g.tenant, include_inactive=False)
    classes = [
        {
            "id":         c["id"],
            "title":      c["name"],
            "name":       c["name"],
            "schedule":   f"{c.get('schedule_day','') or ''} {c.get('schedule_time','') or ''}".strip() or "TBD",
            "instructor": c.get("instructor") or "",
            "capacity":   c.get("capacity") or 0,
            "is_active":  bool(c.get("is_active", 1)),
        }
        for c in raw
    ]
    return jsonify({"ok": True, "classes": classes})


@vessel_bp.route('/api/class/create', methods=['POST'])
@require_sm_access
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
    term_id = (data.get('term_id') or '').strip()
    if term_id:
        update_class(g.tenant, class_id, term_id=term_id)

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_created', f'Class "{name}" created', request.remote_addr)
    return jsonify({"ok": True, "class_id": class_id})


@vessel_bp.route('/api/class/delete/<class_id>', methods=['POST'])
@require_sm_access
def api_class_delete(class_id):
    """Soft-delete (deactivate) a class."""
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_deleted', f'Class {class_id} archived', request.remote_addr)
    update_class(g.tenant, class_id, is_active=0)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class/<class_id>/update', methods=['POST'])
@require_sm_access
def api_class_update(class_id):
    """Update editable class fields from either caller.

    Originally capacity-only (BigYes's SM class panel, still the only field
    it sends). Extended 2026-11-08 for ImprovazApp's Edit Class slide-over,
    which also needs name/instructor/day/time — all optional, only fields
    actually present in the JSON body are touched, so BigYes's existing
    capacity-only calls are unaffected.
    """
    data   = request.get_json(silent=True) or {}
    fields = {}

    if 'capacity' in data:
        try:
            capacity = int(data.get('capacity') or 0)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Capacity must be a whole number."}), 400
        if capacity < 0:
            return jsonify({"ok": False, "error": "Capacity cannot be negative."}), 400
        fields['capacity'] = capacity

    if 'title' in data or 'name' in data:
        name = (data.get('title') or data.get('name') or '').strip()
        if not name:
            return jsonify({"ok": False, "error": "Class name cannot be blank."}), 400
        fields['name'] = name

    if 'instructor' in data:
        fields['instructor'] = (data.get('instructor') or '').strip() or None

    if 'schedule_day' in data or 'day' in data:
        fields['schedule_day'] = (data.get('schedule_day') or data.get('day') or '').strip() or None

    if 'schedule_time' in data or 'time' in data:
        fields['schedule_time'] = (data.get('schedule_time') or data.get('time') or '').strip() or None

    if 'min_attendees' in data:
        try:
            minimum = int(data.get('min_attendees') or 0)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Minimum sign-ups must be a whole number."}), 400
        if minimum < 1:
            return jsonify({"ok": False, "error": "Minimum sign-ups must be at least 1."}), 400
        fields['min_attendees'] = minimum

    if not fields:
        return jsonify({"ok": False, "error": "No editable fields supplied."}), 400

    update_class(g.tenant, class_id, **fields)
    return jsonify({"ok": True, **fields})


@vessel_bp.route('/api/class/<class_id>/set-active', methods=['POST'])
@require_sm_access
def api_class_set_active(class_id):
    """Deactivate (hide from students/schedule, keep data) or reactivate a class."""
    active = 1 if (request.get_json(silent=True) or {}).get('active') else 0
    update_class(g.tenant, class_id, is_active=active)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_reactivated' if active else 'class_deactivated',
               f'Class {class_id} {"reactivated" if active else "deactivated"}', request.remote_addr)
    return jsonify({"ok": True, "is_active": active})


@vessel_bp.route('/api/class/<class_id>/remove', methods=['POST'])
@require_sm_access
def api_class_remove(class_id):
    """Delete a class (soft: hidden everywhere, rows kept so history is not lost)."""
    from vessel_engine.db.schedule import remove_class
    remove_class(g.tenant, class_id)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_removed', f'Class {class_id} deleted', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/class/assign-teacher', methods=['POST'])
@require_vessel_auth
def api_class_assign_teacher():
    """Assign an instructor to a class by teacher_id.

    Args (JSON body):
        class_id (str).
        teacher_id (str): Vessel client row id of the teacher.
    """
    from vessel_engine.db import _p, _db, execute as _vexec

    data       = request.get_json(silent=True) or {}
    class_id   = (data.get('class_id') or '').strip()
    teacher_id = (data.get('teacher_id') or '').strip()
    if not class_id or not teacher_id:
        return jsonify({"ok": False, "error": "class_id and teacher_id required"}), 400

    p, db        = _p(g.tenant), _db(g.tenant)
    teacher      = fetch_one(f"SELECT full_name FROM {p}_clients WHERE id = ?", (teacher_id,), db=db)
    teacher_name = teacher['full_name'] if teacher else ''
    _vexec(f"UPDATE {p}_classes SET instructor = ? WHERE id = ?", (teacher_name, class_id), db=db)
    return jsonify({"ok": True, "teacher_name": teacher_name})


@vessel_bp.route('/api/class/<class_id>/students')
@require_vessel_auth
def api_class_students(class_id):
    """Return the students enrolled in a class.

    Hides superadmin ghost rows from non-superadmin callers.

    Response:
        JSON {ok, students: [{id, name, initials, pts, streak, tint, email, identity}]}.
    """
    all_clients  = get_clients_as_users(g.tenant)
    person       = getattr(g, 'current_person', None)
    person_email = (person['email'] if person else '') or ''
    is_superadmin = is_superadmin_email(g.tenant, person_email)
    if not is_superadmin:
        _vessel_superadmins = get_superadmin_emails(g.tenant)
        all_clients = [c for c in all_clients if c.get('email') not in _vessel_superadmins]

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

    Response: {ok, challenge: {...}|null, responses: [{student_name, response_text, submitted_at}]}.
    """
    from vessel_engine.db import _p, _db, _ensure_challenge_schema
    from database import fetch_all as _fa
    p, db = _p(g.tenant), _db(g.tenant)
    _ensure_challenge_schema(g.tenant)

    challenge_row = _fa(
        f"SELECT * FROM {p}_challenges WHERE class_id = ? AND is_active = 1 "
        f"ORDER BY created_at DESC LIMIT 1",
        (class_id,), db=db
    )
    if not challenge_row:
        return jsonify({'ok': True, 'challenge': None, 'responses': []})

    challenge  = dict(challenge_row[0])
    ch_id      = challenge['id']
    resp_rows  = _fa(
        f"SELECT cr.response_text, cr.submitted_at, c.full_name AS student_name "
        f"FROM {p}_challenge_responses cr "
        f"LEFT JOIN {p}_clients c ON c.id = cr.student_id "
        f"WHERE cr.challenge_id = ? ORDER BY cr.submitted_at ASC",
        (ch_id,), db=db
    )
    responses = [dict(r) for r in resp_rows]
    return jsonify({'ok': True, 'challenge': challenge, 'responses': responses})


# ---------------------------------------------------------------------------
# API — Attendance (JSON endpoint for ensemble_room.html)
# ---------------------------------------------------------------------------

def _roll_call_day(raw) -> str | None:
    """Validate a YYYY-MM-DD roll-call day; blank means today. None when malformed."""
    from datetime import date as _d
    if not raw:
        return vessel_today(g.tenant).isoformat()
    try:
        return _d.fromisoformat(str(raw).strip()).isoformat()
    except ValueError:
        return None


@vessel_bp.route('/api/attendance', methods=['POST'])
@require_vessel_auth
def api_attendance_mark():
    """Mark (or change) a student's attendance for a class on a day; idempotent.

    Args (JSON body):
        student_id (str).
        class_id   (str, optional).
        status     (str): 'present' | 'late' | 'absent'. Default: 'present'.
        date       (str, optional): YYYY-MM-DD roll-call day; default today.

    One record per student/class/day: re-marking updates it (absent is stored too, so it
    survives a refresh) and points are awarded once, not per click.
    """
    from vessel_engine.db import _p, _db
    from vessel_engine.db.attendance_state import STATUSES, set_attendance

    data       = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    class_id   = (data.get('class_id') or '').strip() or None
    status     = (data.get('status') or 'present').strip()
    day        = _roll_call_day(data.get('date'))

    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400
    if status not in STATUSES:
        return jsonify({"ok": False, "error": "status must be present, late or absent"}), 400
    if day is None:
        return jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400
    refusal = attendance_refusal(class_id)
    if refusal:
        return jsonify({"ok": False, "error": refusal}), 403
    from vessel_engine.db.attendance_week import FUTURE_DAY, is_future_day
    if is_future_day(day, vessel_today(g.tenant)):
        return jsonify({"ok": False, "error": FUTURE_DAY}), 400
    if class_id:
        from vessel_engine.modules.class_tracker.session_dates import NOT_A_SESSION, is_real_session
        if not is_real_session(g.tenant, class_id, day):
            return jsonify({"ok": False, "error": NOT_A_SESSION}), 400

    result = set_attendance(g.tenant, student_id, class_id, status, day)

    p, db = _p(g.tenant), _db(g.tenant)
    row   = fetch_one(f"SELECT points, full_name FROM {p}_clients WHERE id = ?", (student_id,), db=db)
    new_balance = row['points'] if row else 0
    ae, an, ar  = _actor()
    log_action(
        g.tenant, ae, an, ar, 'attendance_marked',
        f'{row["full_name"] if row else student_id} marked {status}'
        + (f' in class {class_id}' if class_id else '') + f' ({day})',
        request.remote_addr,
    )
    return jsonify({"ok": True, "status": status, "date": day,
                    "points_delta": result["points_delta"], "new_balance": new_balance})


@vessel_bp.route('/api/attendance/day', methods=['GET'])
@require_vessel_auth
def api_attendance_day():
    """Saved roll-call statuses for a class on a day: {"statuses": {student_id: status}}.

    Query: class_id (required), date (YYYY-MM-DD, default today).
    """
    from vessel_engine.db.attendance_state import get_attendance_for_day

    class_id = (request.args.get('class_id') or '').strip()
    day      = _roll_call_day(request.args.get('date'))
    if not class_id:
        return jsonify({"ok": False, "error": "class_id required"}), 400
    refusal = attendance_refusal(class_id)
    if refusal:
        return jsonify({"ok": False, "error": refusal}), 403
    if day is None:
        return jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400
    return jsonify({"ok": True, "date": day,
                    "statuses": get_attendance_for_day(g.tenant, class_id, day)})


# ---------------------------------------------------------------------------
# API — Class finances (stubs)
# Show finances / ticket tiers live in bigyes.py
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/class/<class_id>/finances', methods=['GET'])
@require_vessel_auth
def api_class_finances(class_id):
    """Return class expense fees (stub)."""
    return jsonify({"ok": True, "fees": []})


@vessel_bp.route('/api/class/<class_id>/finances/fee', methods=['POST'])
@require_vessel_auth
def api_class_finances_fee(class_id):
    """Add an expense fee to a class (stub)."""
    import uuid as _uuid
    data        = request.get_json(silent=True) or {}
    title       = (data.get('title') or '').strip()
    fee_amount  = float(data.get('fee_amount') or 0)
    if not title:
        return jsonify({"ok": False, "error": "title required"}), 400
    fee = {"id": str(_uuid.uuid4()), "title": title, "fee_amount": fee_amount}
    return jsonify({"ok": True, "fee": fee})


# ---------------------------------------------------------------------------
# API — Scraper syncs (BigYes backstage)
# ---------------------------------------------------------------------------

def _scraper(tenant=None):
    """Lazy import of a scraper module from scripts/.

    With a tenant, uses scripts/scrape_<vessel_slug>.py when that file exists
    (ImprovazApp syncs from Meetup via scrape_improvazilla.py); otherwise, and
    for callers that pass no tenant, the BigYes scraper.

    Dynamically adds the project-root scripts/ directory to sys.path so the
    standalone scrape_bigyes module can be imported without installing it as
    a package.  schedule.py is at vessel_engine/routes/schedule.py so we go
    up two directories to reach the project root.
    """
    import os
    import sys
    scripts_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'scripts')
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    slug = ((tenant or {}).get('vessel_slug') or '').replace('-', '_')
    if slug and slug != 'bigyes' and os.path.exists(os.path.join(scripts_dir, f'scrape_{slug}.py')):
        import importlib  # noqa: PLC0415
        return importlib.import_module(f'scrape_{slug}')
    import scrape_bigyes  # noqa: PLC0415
    return scrape_bigyes


@vessel_bp.route('/api/backstage/sync-classes', methods=['POST'])
@require_sm_access
def api_sync_classes():
    """Scrape class listings from the live site into the vessel DB."""
    try:
        result = _scraper(g.tenant).scrape_classes_into(g.tenant)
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
# API — Scene library / spontaneity stubs
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/backstage/reports/export', methods=['POST'])
@require_vessel_auth
def api_backstage_reports_export():
    """Export reports (stub — requires Google Drive credentials in Inscribe Runes)."""
    return jsonify({"ok": False, "error": "Export not yet configured — set up Google Drive credentials in Inscribe Runes to enable this."})


@vessel_bp.route('/api/backstage/scenes/save', methods=['POST'])
@require_vessel_auth
def api_backstage_scenes_save():
    """Save a scene to the scene library (stub)."""
    import uuid as _uuid
    data  = request.get_json(silent=True) or {}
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
    """Add an item to a spontaneity pool (stub)."""
    import uuid as _uuid
    data = request.get_json(silent=True) or {}
    item = {
        "id":        str(_uuid.uuid4()),
        "content":   (data.get('content') or '').strip(),
        "pool_type": data.get('pool_type') or 'locations',
    }
    return jsonify({"ok": True, "item": item})
