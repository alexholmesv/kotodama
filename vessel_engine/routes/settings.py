"""vessel_engine/routes/settings.py — Profile, dashboard, role-switch, and settings routes.

Covers:
  - /dashboard          (multi-role aware)
  - /profile            (student profile page)
  - /settings           (account settings)
  - /profile/edit       (redirect shim)
  - /privacy            (public privacy page)
  - /privacy-policy     (legacy redirect)
  - /switch-role/<role> (owner/SM role switcher)
  - /switch-view/<role> (scene switcher — upserts client record)
  - /backstage/activity-log
  - /api/profile/*      (self-service profile API)
  - /api/privacy/export (GDPR data export)
"""

import json

import bcrypt
from flask import Response, abort, g, jsonify, redirect, request, session, url_for

from database import fetch_one, fetch_all, get_platform_db
from extensions import limiter
from shared_backend.services.tenant_service import get_tenant_config
from vessel_engine.auth import require_vessel_auth
from vessel_engine.password_policy import check_new_password
from vessel_engine.context import get_superadmin_emails, is_superadmin_email, _build_bigyes_context
from vessel_engine.db.owner_clients import ensure_demo_member
from vessel_engine.db._helpers import _table_exists
from vessel_engine.db.attendance_history import sessions_attended
from vessel_engine.db.profile_points import profile_points
from vessel_engine.db import (
    get_activity_log,
    get_attendance_stats,
    get_belt_distribution,
    _check_and_award_trophies,
    get_classes,
    get_clients,
    get_clients_as_users,
    get_dashboard_stats,
    get_payment_summary_kpi,
    get_shifts,
    get_student_trophies,
    get_students_for_messaging,
    get_terms,
    get_weekly_calendar,
    seed_default_terms,
    update_client_extended,
)
from vessel_engine.modules import feature_enabled
from vessel_engine.modules.shows.db import get_shows
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor, _can_switch_view
from vessel_engine.test_accounts import is_demo_owner
from vessel_engine.staff_roles import MEMBER_TYPES, admin_identity

# ---------------------------------------------------------------------------
# Role-switch constants
# ---------------------------------------------------------------------------

VALID_ROLES: set[str] = {'owner', 'stage_manager', 'teacher', 'student', 'manager'}

# Each role redirects to its canonical landing page after a view switch
ROLE_REDIRECT: dict[str, str] = {
    'owner':         '/dashboard',
    'manager':       '/dashboard',
    'stage_manager': '/dashboard',
    'teacher':       '/ensemble-room',
    'student':       '/profile',
}

# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _has_instance_template(template_name: str) -> bool:
    """Return True if the current vessel has a local override for template_name.

    Checks for a file at instances/<slug>/templates/<template_name> inside the
    Flask root path so the dashboard route can dispatch to the vessel-specific
    admin.html when it exists.

    Args:
        template_name: Jinja template filename to check (e.g. 'admin.html').

    Returns:
        bool: True when the instance-level file is present on disk.
    """
    import os
    from flask import current_app
    slug = g.tenant.get('vessel_slug') or g.tenant.get('slug', '')
    instances_dir = current_app.config.get('INSTANCES_DIR', 'instances')
    path = os.path.join(
        current_app.root_path, instances_dir, slug, 'templates', template_name
    )
    return os.path.isfile(path)


def _ensure_owner_client(tenant: dict, person: dict, target_role: str) -> None:
    """Upsert a by_clients row for the owner so they can fully participate in
    every view without a separate account.

    Called whenever an owner (or stage manager with switch access) changes their
    active role via the scene-switcher.  The identity column is set to the target
    role so that every query that filters by identity (messaging, callboard
    all_students blast, etc.) naturally includes the owner.

    Side-effects when switching to 'student':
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
    email = person['email']
    full_name = person.get('full_name') or email.split('@')[0].replace('.', ' ').title()

    # Member views keep their own name; owner and admin views use the vessel's admin identity
    # (manager; stage_manager only where the vessel already uses it).
    identity = target_role if target_role in MEMBER_TYPES else admin_identity(tenant)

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

    # No volunteer flag here: ImprovazApp has no volunteers, and previewing a role must not label the owner as one.

    # Enroll in all active classes when acting as student or teacher so they
    # can receive/deploy challenges in any class context.
    if target_role in ('student', 'teacher'):
        class_ids = _fetch_all(
            f"SELECT id FROM {p}_classes WHERE is_active = 1", (), db=db
        )
        existing_enroll = {
            row['class_id']
            for row in _fetch_all(
                f"SELECT class_id FROM {p}_enrollments WHERE client_id = ?",
                (client_id,), db=db
            )
        }
        for cls in class_ids:
            if cls['id'] not in existing_enroll:
                _exec(
                    f"INSERT INTO {p}_enrollments (id, client_id, class_id) "
                    f"VALUES (?, ?, ?)",
                    (str(_uuid.uuid4()), client_id, cls['id']), db=db
                )


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@vessel_bp.route('/dashboard')
@require_vessel_auth
def dashboard():
    """Render the vessel dashboard — multi-role and multi-archetype aware.

    Vessels with a custom admin.html (BigYes) use that as their main dashboard.
    All others (dojo, gym) render the generic dashboard.html with stats, belt
    distribution, and weekly calendar data.
    """
    if g.tenant.get('elemental_affinity') == 'dojo':
        from vessel_engine.dojo_dashboard import render_dashboard
        return render_dashboard()
    config = get_tenant_config(g.tenant)
    stats = get_dashboard_stats(g.tenant)
    clients = get_clients(g.tenant)
    classes = get_classes(g.tenant)

    # Vessels with a custom admin.html use it as their main dashboard
    if _has_instance_template('admin.html'):
        # admin.html is the staff dashboard. A student's dashboard is their own page (Alex, 2026-12-17):
        # login sends everyone but stage managers here, so a student must be passed on, never shown staff stats.
        if (g.current_identity or {}).get('identity_type') == 'student':
            return redirect(ROLE_REDIRECT['student'])
        ctx = _build_bigyes_context(
            g.tenant,
            show_roster=False,
            show_section=None,
            active_page='dashboard',
        )
        ctx['shows'] = get_shows(g.tenant, upcoming_only=True) if feature_enabled(g.tenant, 'shows') else []
        return render_vessel_template('admin.html', **ctx)

    belt_dist = get_belt_distribution(g.tenant)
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
# Role / view switching
# ---------------------------------------------------------------------------

@vessel_bp.route('/switch-role/<role>')
@require_vessel_auth
def switch_role(role):
    """Switch the active view role and redirect to that role's home page.

    Permitted for vessel owners and stage managers. Switching to 'owner'
    clears the override so the user returns to their natural identity.

    Args:
        role: Target role string — must be in VALID_ROLES.
    """
    if role not in VALID_ROLES:
        abort(404)
    if not _can_switch_view(g.current_identity):
        abort(403)
    if role == 'owner':
        session_import().pop('vessel_active_role', None)
    else:
        session_import()['vessel_active_role'] = role
    _sync_demo_member(role)
    return redirect(ROLE_REDIRECT.get(role, '/dashboard'))


@vessel_bp.route('/switch-view/<role>')
@require_vessel_auth
def switch_view(role):
    """Alias for /switch-role used by the _scene_switcher partial.

    Permitted for vessel owners and stage managers. When an owner or stage
    manager switches views, their by_clients record is upserted to match the
    target role so the entire UI (profile, messaging, challenges, callboard
    blasts) treats them as a real participant in that role.

    Args:
        role: Target role string — must be in VALID_ROLES.
    """
    if role not in VALID_ROLES:
        abort(404)
    if not _can_switch_view(g.current_identity):
        abort(403)
    session_import()['vessel_active_role'] = role
    # Provision / sync the owner's vessel client record for the target role
    if g.current_person:
        _ensure_owner_client(g.tenant, g.current_person, role)
    _sync_demo_member(role)
    return redirect(ROLE_REDIRECT.get(role, '/dashboard'))


def _sync_demo_member(role: str) -> None:
    """On every view switch, re-enrol the demo owner so classes created since the last switch are included."""
    if is_demo_owner(g.current_person, g.current_identity):
        ensure_demo_member(g.tenant, g.current_person, role)


def session_import():
    """Lazy import of Flask session to avoid circular import at module load."""
    from flask import session
    return session


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/activity-log')
@require_vessel_auth
def backstage_activity_log():
    """Render the activity audit log with optional name/role/date filters.

    Only accessible to admin staff and owners via require_vessel_auth.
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


# ---------------------------------------------------------------------------
# Profile page (student-facing)
# ---------------------------------------------------------------------------

@vessel_bp.route('/profile')
@require_vessel_auth
def profile():
    """Render the current user's profile page."""
    from vessel_engine.db import _p, _db, _check_and_award_trophies

    person = g.current_person
    p, db = _p(g.tenant), _db(g.tenant)
    client = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (person['email'],), db=db)
    user = dict(client) if client else {'id': '', 'yes_and_points': 0, 'is_volunteer': False}
    if client:
        user['yes_and_points'] = profile_points(dict(client), g.current_identity)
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
        # Build a name→email map for instructors so we can pass teacher_email to the template.
        # Any active client can instruct (an admin may also teach); real teachers win name clashes.
        _teacher_email_map: dict[str, str] = {}
        for _t in fetch_all(
            f"SELECT full_name, email FROM {_p(g.tenant)}_clients "
            f"WHERE is_active = 1 AND email IS NOT NULL AND email != '' "
            f"ORDER BY CASE WHEN identity = 'teacher' THEN 1 ELSE 0 END",
            db=_db(g.tenant)
        ):
            _teacher_email_map[(_t['full_name'] or '').strip()] = _t['email'] or ''

        # An instructor with no client record or email (e.g. the owner who also teaches) is
        # reached through this vessel's own admin inbox, never BigYes's hardcoded accounts.
        _admin_inbox = next(iter(sorted(get_tenant_config(g.tenant).get('superadmin_emails') or [])), '')

        for c in rows:
            day = c.get('schedule_day') or ''
            time = c.get('schedule_time') or ''
            instructor = c.get('instructor') or '—'
            parts = instructor.split()
            initials = (
                (parts[0][0] + parts[-1][0]).upper()
                if len(parts) >= 2
                else instructor[:2].upper()
            )
            shaped_classes.append({
                'id': c['id'],
                'title': c['name'],
                'schedule': f"{day} {time}".strip() or 'TBD',
                'teacher_name': instructor,
                'teacher_initials': initials,
                'teacher_email': _teacher_email_map.get(instructor.strip(), '') or _admin_inbox,
                'start_date': '',
                'end_date': '',
            })

    # Build shows + shifts for volunteer section
    all_shows = get_shows(g.tenant) if feature_enabled(g.tenant, 'shows') else []
    all_shifts = get_shifts(g.tenant)

    def _initials(name: str) -> str:
        """Return two-letter initials from a full name string."""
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

    # Fetch trophies and contacts for the current student
    _check_and_award_trophies(g.tenant, person['email'])
    trophies = get_student_trophies(g.tenant, person['email'])
    _caller_is_superadmin = is_superadmin_email(g.tenant, person.get('email', ''))
    _caller_identity = (g.current_identity or {}).get('identity_type', 'student')
    contacts = get_students_for_messaging(
        g.tenant, person['email'],
        hidden_emails=None if _caller_is_superadmin else get_superadmin_emails(g.tenant),
        classmates_only=(_caller_identity == 'student'),
    )

    # ── Points breakdown stats ──────────────────────────────────────────────
    attendance_count = 0
    challenges_count = 0
    challenges_wins = 0
    shifts_claimed = 0
    if student_id:
        attendance_count = sessions_attended(g.tenant, student_id) if _table_exists(db, f"{p}_attendance") else 0

        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_challenge_responses WHERE student_email = ?",
            (person['email'],), db=db
        )
        challenges_count = row['n'] if row else 0

        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_challenge_ratings r "
            f"JOIN {p}_challenge_responses cr ON cr.id = r.response_id "
            f"WHERE cr.student_email = ? AND r.is_favorite = 1",
            (person['email'],), db=db
        )
        challenges_wins = row['n'] if row else 0

        row = fetch_one(
            f"SELECT COUNT(*) AS n FROM {p}_volunteer_shifts "
            f"WHERE student_id = ? AND status = 'accepted'",
            (student_id,), db=db
        )
        shifts_claimed = row['n'] if row else 0

    attendance_pts = attendance_count * 10
    challenge_pts  = challenges_count * 1 + challenges_wins * 10
    shift_pts      = shifts_claimed * 20
    total_pts      = user.get('yes_and_points', 0)

    # Additive keys for vessels that show the full points story (ImprovazApp); other vessels' templates ignore them.
    redeemed_pts = showcases_attended = 0
    if student_id:
        if feature_enabled(g.tenant, 'promotions'):
            from vessel_engine.modules.promotions import db as _promo_db
            redeemed_pts = _promo_db.total_spent(g.tenant, student_id)
        if feature_enabled(g.tenant, 'showcases'):
            from vessel_engine.modules.showcases.overview import my_showcase_overview
            showcases_attended = my_showcase_overview(g.tenant, student_id)['summary']['attended']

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
        'balance_pts':       total_pts,                    # what is left to spend
        'redeemed_pts':      redeemed_pts,                 # spent on prizes
        'lifetime_pts':      total_pts + redeemed_pts,     # everything ever earned
        'showcases_attended': showcases_attended,          # showcases the student signed up for whose date has come
        'total_bar':         min(total_pts % 100 or (100 if total_pts >= 100 else 0), 100),
    }

    my_payments = None
    if student_id:
        try:
            from vessel_engine.db import class_payments as _cp
            my_payments = _cp.student_history(g.tenant, student_id)
            if not my_payments['payments'] and not my_payments['owed']:
                my_payments = None
        except Exception:
            my_payments = None

    return render_vessel_template(
        'profile.html',
        my_payments=my_payments,
        user=user,
        student_id=student_id,
        classes=shaped_classes,
        shows_json=json.dumps(shows_with_slots),
        trophies=trophies,
        contacts_json=json.dumps(contacts),
        points_breakdown=points_breakdown,
        active_page='profile',
    )


# ---------------------------------------------------------------------------
# Settings / privacy pages
# ---------------------------------------------------------------------------

@vessel_bp.route('/privacy')
def privacy():
    """Render the privacy policy page (public — no auth required).

    A signed-in visitor goes through require_vessel_auth so the page knows who they are
    (name, avatar, role sidebar); a logged-out visitor still sees the public page.
    """
    if session.get('vessel_person_id') and session.get('vessel_slug') == g.tenant['vessel_slug']:
        return _privacy_signed_in()
    return render_vessel_template('privacy.html', active_page='privacy')


@require_vessel_auth
def _privacy_signed_in():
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


# ---------------------------------------------------------------------------
# API — Profile (self)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/profile/update-self', methods=['POST'])
@require_vessel_auth
def api_profile_update_self():
    """Update the current user's own display name, bio, and avatar.

    Accepts JSON: {full_name/name/first_name+last_name, bio, avatar}.
    Name and bio are written to {prefix}_clients; avatar is written to the
    platform identities row.

    Returns:
        JSON {ok, name, initials, avatar_url}.
    """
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
                updates.append('avatar = ?')
                vals.append((data['avatar'] or '').strip())
            if 'bio' in data and not client:
                updates.append('bio = ?')
                vals.append((data['bio'] or '').strip())
            if updates:
                vals.append(identity['id'])
                db.execute(f"UPDATE identities SET {', '.join(updates)} WHERE id = ?", vals)
                db.commit()
        db.close()

    # Build the display name and initials for JS to update the UI
    from vessel_engine.db import _p, _db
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
    initials = (
        (parts[0][0] + parts[-1][0]).upper()
        if len(parts) >= 2
        else (full_name[:2].upper() if full_name else '')
    )
    # Echo back the submitted avatar rather than reading g.current_identity: that's a
    # per-request row snapshot taken before this handler's UPDATE above, so it never
    # reflects the change just made — returning it here silently echoed the OLD avatar
    # back to the client that just replaced it (fix for 6.10).
    if 'avatar' in data:
        avatar_raw = (data['avatar'] or '').strip()
    else:
        avatar_raw = (g.current_identity or {}).get('avatar') or ''
    return jsonify({"ok": True, "name": full_name, "initials": initials, "avatar_url": avatar_raw or None})


@vessel_bp.route('/api/profile/upload-avatar', methods=['POST'])
@require_vessel_auth
def api_profile_upload_avatar():
    """Upload a profile photo to Supabase Storage and return the public URL.

    Accepts a multipart/form-data POST with a single ``avatar`` file field
    (JPEG or PNG, server-side limit: 3 MB).  Falls back gracefully with a
    descriptive error when Supabase env vars are not configured.

    Returns:
        JSON {"ok": true, "url": "<public_url>"} on success.
        JSON {"ok": false, "error": "<reason>"} on failure.
    """
    from shared_backend.utils.supabase_storage import is_configured, upload_avatar

    if not is_configured():
        return jsonify({
            "ok":      False,
            "error":   "Supabase storage is not configured on this server.",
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
    """Verify current password and update to new password in the platform persons table.

    Expects JSON: {current_password, new_password}.

    Returns:
        JSON {ok: true} on success.
        JSON {ok: false, error: "..."} on validation failure.
    """
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or data.get('current') or ''
    new_pw = (data.get('new_password') or data.get('new') or '').strip()

    if not current_pw or not new_pw:
        return jsonify({"ok": False, "error": "Both current and new password are required."}), 400
    problem = check_new_password(new_pw)
    if problem:
        return jsonify({"ok": False, "code": problem[0], "error": problem[1]}), 400

    person = g.current_person
    if not bcrypt.checkpw(current_pw.encode(), person['password_hash'].encode()):
        return jsonify({"ok": False, "error": "Current password is incorrect."}), 400

    new_hash = bcrypt.hashpw(new_pw.encode(), bcrypt.gensalt(rounds=12)).decode()

    from database import open_platform_db
    db = open_platform_db()
    db.execute("UPDATE persons SET password_hash = ? WHERE id = ?", (new_hash, person['id']))
    db.commit()
    db.close()

    # A real password was just chosen (policy-checked above), so a pending forced-change
    # flag is satisfied; otherwise the blocking modal would linger until next login.
    from vessel_engine.db import _p, _db as _vdb, execute as _vexec
    try:
        _vexec(
            f"UPDATE {_p(g.tenant)}_clients SET must_change_password = 0 WHERE email = ?",
            (person['email'],), db=_vdb(g.tenant)
        )
    except Exception:
        pass

    return jsonify({"ok": True})


@vessel_bp.route('/api/profile/change-email', methods=['POST'])
@limiter.limit("10 per hour")
@require_vessel_auth
def api_profile_change_email():
    """Change the signed-in person's own email (their sign-in name) after re-entering their password.

    Expects JSON: {new_email, current_password}. Takes effect at once; the old and the new address both get a
    notice (Alex, 2026-12-17). Platform superadmins and the demo owner are refused (their address is configuration).

    Returns:
        JSON {ok: true, email} or {ok: false, code, error}.
    """
    from vessel_engine import email_change as ec
    from vessel_engine.db import _db, _p, log_action
    data = request.get_json(silent=True) or {}
    current_pw = data.get('current_password') or ''
    person = g.current_person
    if not person:
        return jsonify({"ok": False, "error": "Not authenticated"}), 401
    try:
        pw_ok = bool(current_pw) and bcrypt.checkpw(current_pw.encode(), (person.get('password_hash') or '').encode())
    except ValueError:                       # no usable hash stored (e.g. an account that never set a password)
        pw_ok = False
    if not pw_ok:
        return jsonify({"ok": False, "code": "wrong_password", "error": "Current password is incorrect."}), 400
    if is_superadmin_email(g.tenant, person.get('email', '')) or is_demo_owner(person, g.current_identity):
        return jsonify({"ok": False, "code": "not_allowed",
                        "error": "This account's email is set by Kotodama support."}), 403
    old = (person.get('email') or '').strip().lower()
    client = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE LOWER(email) = ?", (old,), db=_db(g.tenant))
    if not client:
        return jsonify({"ok": False, "code": ec.NOT_FOUND, "error": "You are not on this school's roster."}), 404
    try:
        change = ec.change_email(g.tenant, client['id'], data.get('new_email'))
    except ec.EmailChangeError as exc:
        return jsonify({"ok": False, "code": exc.code, "error": exc.message}), 400
    try:
        vessel_config = get_tenant_config(g.tenant)
    except Exception:
        vessel_config = None
    ec.notify_changed(g.tenant, change, by_staff=False, vessel_config=vessel_config)
    ae, an, ar = _actor()
    log_action(g.tenant, change['new'], an, ar, 'email_changed',
               f"Changed own email from {change['old']} to {change['new']}", request.remote_addr)
    return jsonify({"ok": True, "email": change['new']})


@vessel_bp.route('/api/profile/forced-password-change', methods=['POST'])
@require_vessel_auth
def api_profile_forced_password_change():
    """Handle the first-login forced password change.

    Expects JSON: {new_password} (or legacy {password}).  Sets must_change_password = 0 in the vessel
    clients table after successfully updating the platform hash.

    Returns:
        JSON {ok: true} on success.
    """
    data = request.get_json(silent=True) or {}
    # The three forced-change modals post {new_password}; older callers sent {password}.
    # Accept both (before 2026-11-23 only {password} was read, so every modal got a 400).
    new_password = (data.get('password') or data.get('new_password') or '').strip()
    problem = check_new_password(new_password)
    if problem:
        return jsonify({"ok": False, "code": problem[0], "error": problem[1]}), 400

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

    from vessel_engine.db import _p, _db as _vdb, execute as _vexec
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
# API — Privacy / GDPR data export
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/privacy/export')
@require_vessel_auth
def api_privacy_export():
    """Return all personal data for the current user as a downloadable JSON file."""
    from vessel_engine.db import _p, _db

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
