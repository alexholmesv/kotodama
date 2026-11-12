"""Shared vessel context data and context builder for BigYes templates.

Extracted from vessel_engine/routes.py (Phase 2.18).  Lives outside routes/
so both routes layer and task/worker code can import without circular-import risk.

Exports:
- _SUPERADMIN_EMAILS: Hard-coded BigYes operator emails (elevated privileges, hidden from non-superadmins)
- _STUDIO_SCHEDULE: Static fallback schedule card data (placeholder when DB empty)
- _BOX_OFFICE: Default box-office summary (placeholder before real data loads)
- DAYS_ORDER: Canonical Mon–Sun order for week-grid builders
- _build_bigyes_context(): Full context dict for admin.html / ensemble_room.html
"""

import json

from flask import g
from vessel_engine.db import (
    get_classes,
    get_clients_as_users,
    get_shifts,
)
from vessel_engine.modules import feature_enabled
from vessel_engine.modules.shows.db import get_show_types, get_shows

# ── Module Constants ────────────────────────────────────────────────────────

_SUPERADMIN_EMAILS: set[str] = {'admin@bigyes.com', 'ella@bigyes.com', 'kiva@bigyes.com'}


def get_superadmin_emails(tenant: dict) -> set[str]:
    """Return every superadmin email for this vessel.

    Unions the legacy hardcoded _SUPERADMIN_EMAILS (BigYes's existing 3
    accounts -- kept so nothing already live silently loses access) with
    this vessel's own configured list, read from Runes
    (config['superadmin_emails'], see DEFAULT_CONFIG in
    shared_backend/services/tenant_service.py). New vessels (e.g.
    Improvazilla) should add their admin accounts via
    update_tenant_config(slug, {"superadmin_emails": [...]}) rather than
    editing this hardcoded set.

    Args:
        tenant: vessel tenant dict (g.tenant)

    Returns:
        set[str]: every email with superadmin privileges on this vessel
    """
    from shared_backend.services.tenant_service import get_tenant_config
    configured = set(get_tenant_config(tenant).get('superadmin_emails') or [])
    return _SUPERADMIN_EMAILS | configured


def is_superadmin_email(tenant: dict, email: str) -> bool:
    """Check whether `email` has superadmin privileges on this vessel.

    See get_superadmin_emails() for where that set comes from.
    """
    return bool(email) and email in get_superadmin_emails(tenant)

_STUDIO_SCHEDULE: list[dict] = [
    {"id": "ss001", "days": "Mon & Wed", "time": "7–9 PM", "level": "L1",
     "title": "Foundations of Yes", "room": "Annex Studio", "room_tag": "annex",
     "instructor": "—", "enrolled": 0, "capacity": 16},
    {"id": "ss002", "days": "Tue & Thu", "time": "7–9 PM", "level": "L2",
     "title": "Game of the Scene", "room": "Loring Stage", "room_tag": "loring",
     "instructor": "—", "enrolled": 0, "capacity": 14},
]

_BOX_OFFICE: dict = {
    "cash_flow_24h": 0.0,
    "pipeline_total": 0.0,
    "overdue_invoices": 0,
    "shows": [],
}

DAYS_ORDER: list[str] = [
    'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday',
]


# ── BigYes Context Builder ──────────────────────────────────────────────────

def _build_bigyes_context(tenant: dict, **overrides) -> dict:
    """Build full template context for BigYes admin.html / ensemble_room.html.

    Fetches all live vessel data (users, classes, shows, shifts, show_types),
    filters superadmin ghost rows from non-superadmin viewers, builds week-grid
    and calendar data, and serializes JSON blobs for client-side rendering.

    Args:
        tenant: Active vessel tenant dict (from g.tenant, requires keys: vessel_slug, vessel_db_path)
        **overrides: Key/value pairs merged into returned context last (allows callers to override)

    Returns:
        dict: Full template context ready to unpack into render_vessel_template().
              Keys include: shows, classes, users, shifts, week_days, week_sessions, roster_json,
              is_superadmin, box_office_json, student_count, teacher_count, terms, etc.
    """
    from datetime import date as _date, timedelta as _td

    all_users = get_clients_as_users(tenant, include_inactive=True)
    all_classes = get_classes(tenant)
    shows_on = feature_enabled(tenant, 'shows')
    all_shows = get_shows(tenant) if shows_on else []
    all_shifts = get_shifts(tenant)
    all_show_types = get_show_types(tenant) if shows_on else []

    # Hide ghost owner-client rows from non-superadmin viewers so owners can
    # assign themselves to classes / volunteer pools without leaking their
    # admin address into every roster.
    person = getattr(g, 'current_person', None)
    person_email = (person['email'] if person else '') or ''
    is_superadmin = is_superadmin_email(tenant, person_email)
    if not is_superadmin:
        _vessel_superadmins = get_superadmin_emails(tenant)
        all_users = [u for u in all_users if u['email'] not in _vessel_superadmins]

    today = _date.today()
    week_start = today - _td(days=today.weekday())
    week_end = week_start + _td(days=6)
    _day_idx = {
        "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
        "Friday": 4, "Saturday": 5, "Sunday": 6,
    }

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

    # Enrollment count per class, derived from each user's enrolled_classes
    # (same approach already used for the Finances and Ensemble Room pages).
    # This used to be hardcoded to 0 below, so the Dashboard's "This Week"
    # calendar showed "0 enrolled" on every class regardless of real roster
    # size, while Classes & Cohorts — built from the same all_classes/
    # all_users data — showed the correct counts.
    _enrolled_count_by_class: dict = {}
    for u in all_users:
        for ec in (u.get('enrolled_classes') or []):
            cid = ec.get('id')
            if cid:
                _enrolled_count_by_class[cid] = _enrolled_count_by_class.get(cid, 0) + 1

    # Meetup-cancelled sessions stay on the strip but flagged (status comes from Meetup only).
    try:
        from vessel_engine.db.session_rsvps import get_calendar_sessions
        _cancelled = {(r['class_id'], r['date']) for r in
                      get_calendar_sessions(tenant, week_start.isoformat(), week_end.isoformat())
                      if r['status'] == 'cancelled'}
    except Exception:
        _cancelled = set()

    week_sessions = []
    for cls in all_classes:
        day = cls.get('schedule_day') or ''
        if day not in _day_idx:
            continue
        cls_day = week_start + _td(days=_day_idx[day])
        week_sessions.append({
            "cancelled": (cls.get('id'), cls_day.isoformat()) in _cancelled,
            "id":       cls.get('id'),
            "day":      day[:3],
            "date":     cls_day.strftime("%-d %b"),
            "iso":      cls_day.isoformat(),
            "time":     cls.get('schedule_time') or '—',
            "title":    cls.get('name') or '',
            "count":    _enrolled_count_by_class.get(cls.get('id'), 0),
            "is_today": cls_day == today,
        })

    roster = [
        {
            "id":                        u['id'],
            "name":                      u['name'],
            "level":                     u['level'],
            "team":                      u['team'],
            "status":                    u['status'],
            "lastShow":                  u['lastShow'],
            "points":                    u['points'],
            "initials":                  u['initials'],
            "tint":                      u['tint'],
            "is_volunteer":              u['is_volunteer'],
            "role_type":                 u['role_type'],
            "email":                     u['email'],
            "bio":                       u['bio'],
            "enrolled_classes":          u['enrolled_classes'],
            "identity":                  u['identity'],
            "can_view_finances":         u['can_view_finances'],
            "is_active":                 u['is_active'],
            "joined_at":                 u['joined_at'],
            "must_change_password":      u['must_change_password'],
            "password_change_requested": u['password_change_requested'],
            "avatar":                    u['avatar'],
        }
        for u in all_users
    ]

    ctx = {
        "shows":                   all_shows,
        "shifts":                  all_shifts,
        "classes":                 all_classes,
        "users":                   all_users,
        "performers":              all_users,
        "students":                all_users,
        "show_types":              all_show_types,
        "roster_json":             json.dumps(roster),
        "classes_json":            json.dumps(
            [{**dict(c), 'title': c.get('name', '')} for c in all_classes]
        ),
        "show_types_json":         json.dumps(
            [{"id": st["id"], "title": st["title"]} for st in all_show_types]
        ),
        "cast_performers_json":    json.dumps([
            {"id": u["id"], "name": u["name"]}
            for u in all_users
            if u.get("role_type") in {"Company_Player", "Mocatriz"}
        ]),
        "is_superadmin":           is_superadmin,
        "superadmin_email":        person_email if is_superadmin else '',
        "box_office_json":         json.dumps(_BOX_OFFICE),
        "scene_library_json":      json.dumps([]),
        "studio_schedule_json":    json.dumps(_STUDIO_SCHEDULE),
        "custom_spont_pools_json": json.dumps([]),
        "terms":                   [],
        "terms_json":              json.dumps([]),
        "today_label":             today.strftime("%A %-d %B"),
        "week_days":               week_days,
        "week_sessions":           week_sessions,
        "student_count":           sum(1 for u in all_users if u['identity'] == 'student'),
        "teacher_count":           sum(1 for u in all_users if u['identity'] == 'teacher'),
        # Shows whose date falls within the current Mon–Sun ISO calendar week.
        "this_week_shows":         [
            s for s in all_shows
            if s.get('date') and week_start.isoformat() <= s['date'] <= week_end.isoformat()
        ],
        "week_start_iso":          week_start.isoformat(),
        "week_end_iso":            week_end.isoformat(),
    }
    ctx.update(overrides)
    return ctx
