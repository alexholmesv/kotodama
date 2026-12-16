"""Jinja2 template rendering with vessel-aware template resolution.

Handles template loader priority (instance override → archetype → base),
context injection (user identity, locale, permissions, data defaults),
and Jinja2 filter registration (date_long, etc.).
"""
import os
import json
from datetime import date
from jinja2 import FileSystemLoader, ChoiceLoader, TemplateNotFound
from flask import abort, current_app, g
from vessel_engine.staff_roles import is_admin_type
from database import fetch_one

# ── Character Avatars ────────────────────────────────────────────────────────
# DiceBear v9 Adventurer style. Each entry: {"name": str, "url": str}.
# Displayed in personal-info config modal when users don't upload custom photos.
# The `url` is a stable public CDN endpoint. The key stored in `identities.avatar`
# is `char:<index>` (e.g. "char:0").
CHAR_AVATARS: list[dict] = [
    {"name": "The Director",      "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Director&backgroundColor=ffd5dc"},
    {"name": "The Thespian",      "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Thespian&backgroundColor=d1f0e0"},
    {"name": "The Method Actor",  "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Method&backgroundColor=dde4ff"},
    {"name": "The Clown",         "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Clown&backgroundColor=fff3cd"},
    {"name": "The Storyteller",   "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Storyteller&backgroundColor=e8d5f5"},
    {"name": "The Wildcard",      "url": "https://api.dicebear.com/9.x/adventurer/svg?seed=Wildcard&backgroundColor=fce4d6"},
]


# ── Accessibility (Phase 7) ──────────────────────────────────────────────────
ND_ACCESSIBILITY_MODE = 'nd'


def is_nd_mode(person: dict | None) -> bool:
    """True when this person has neurodivergent mode switched on.

    Args:
        person: persons row (g.current_person) or None for anonymous pages.
    Returns:
        False for anonymous visitors and for rows that predate the Phase 7.1
        accessibility_mode column.
    """
    return bool(person) and person.get('accessibility_mode') == ND_ACCESSIBILITY_MODE


def language_switcher_enabled(forced, locales: list) -> bool:
    """Whether the navbar language switcher shows.

    Args:
        forced: the allow_multilang rune: True/False force it, None = auto.
        locales: languages available to the vessel (base language included).

    Returns:
        bool: forced value, or (when auto) True once two or more languages exist.
    """
    return len(locales) >= 2 if forced is None else bool(forced)


def _get_vessel_supported_locales(slug: str) -> list:
    """Scan vessel translations directory for compiled locale .mo files.

    Args:
        slug: vessel slug (e.g. 'bigyes')

    Returns:
        Sorted list of locale code strings (e.g. ['ca', 'en', 'es']).
        Empty list if no translations compiled yet for this vessel.
    """
    instances_dir = current_app.config.get('INSTANCES_DIR', 'instances')
    trans_dir = os.path.join(current_app.root_path, instances_dir, slug, 'translations')
    if not os.path.isdir(trans_dir):
        return []
    locales = []
    for entry in os.scandir(trans_dir):
        if entry.is_dir():
            mo_path = os.path.join(entry.path, 'LC_MESSAGES', 'messages.mo')
            if os.path.isfile(mo_path):
                locales.append(entry.name)
    return sorted(locales)


ARCHETYPE_TEMPLATES_KEY = 'archetype_templates'   # Runes: False = no archetype fallback pages


def _uses_archetype_templates(tenant: dict) -> bool:
    """False when the vessel's Runes switch off the archetype's shared templates (default: on)."""
    from shared_backend.services.tenant_service import get_tenant_config
    return get_tenant_config(tenant).get(ARCHETYPE_TEMPLATES_KEY, True) is not False


def render_vessel_template(template_name: str, **context) -> str:
    """Render a Jinja2 template with vessel-aware loader priority and context injection.

    Template search order (first match wins):
    1. instances/{slug}/templates/ — instance-specific overrides
    2. templates_forge/{archetype}/templates/ — archetype seed
    3. templates_forge/base/templates/ — universal fallback

    Context injection (via setdefault):
    - User identity: current_person, current_identity, name/initials/avatar/tint/role
    - Locale: vessel_current_locale, vessel_base_language, vessel_supported_locales
    - Permissions: is_owner, is_stage_manager, can_view_finances, is_sm_user
    - Data containers: shows, classes, users, performers, students, etc. (emptied by route)
    - Stats defaults: student_count, teacher_count, cast_cp, cast_mo, etc.
    - Date/time: today, today_label, week_label, month_label, week_start_monday, etc.
    - JSON blobs: classes_json, shows_json, roster_json, etc. (for | safe rendering)
    - Misc: tenant, config, terms, notifications, logs, filters

    Jinja bytecode cache is zeroed to ensure template changes in instances/{slug}/
    are visible without process restart.

    Args:
        template_name: relative template path (e.g. 'dashboard.html')
        **context: additional context dict keys to inject

    Returns:
        Rendered HTML string
    """
    slug = g.tenant.get('vessel_slug') or g.tenant['slug']
    archetype = g.tenant.get('elemental_affinity') or g.tenant['business_type']
    root = current_app.root_path
    instances_dir = current_app.config.get('INSTANCES_DIR', 'instances')

    candidates = [
        os.path.join(root, instances_dir, slug, 'templates'),
        os.path.join(root, 'templates_forge', archetype, 'templates'),
        os.path.join(root, 'templates_forge', 'base', 'templates'),
    ]
    if not _uses_archetype_templates(g.tenant):   # the vessel ports its own pages (DojoDesk)
        candidates.pop(1)
    loaders = [FileSystemLoader(p) for p in candidates if os.path.isdir(p)]

    if not loaders:
        raise RuntimeError(
            f"No template directory found for vessel '{slug}' (archetype: {archetype})"
        )

    env = current_app.jinja_env.overlay(loader=ChoiceLoader(loaders))
    # The overlay creates its own isolated bytecode cache, completely separate
    # from app.jinja_env.cache.  Must zero it here or template changes inside
    # instances/<slug>/templates/ are invisible until the process restarts.
    env.cache = {}          # python dict — Jinja uses `if not self.cache: skip`
    env.cache_size = 0      # integer — disables bytecode caching by cap
    env.auto_reload = True

    # ── Custom Filters ──────────────────────────────────────────────────────────

    def _date_long(value):
        """Format ISO date string as long prose format (e.g. 'June 5, 2026').

        Args:
            value: ISO date string (YYYY-MM-DD) or None

        Returns:
            Formatted prose date, or original value if parsing fails or value is None.
        """
        if not value:
            return ''
        try:
            from datetime import datetime
            dt = datetime.strptime(str(value).strip()[:10], '%Y-%m-%d')
            return dt.strftime('%B %-d, %Y')
        except (ValueError, TypeError):
            return str(value)

    env.filters['date_long'] = _date_long

    _DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    _MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

    def _loc_text(value):
        """Localise weekday names and 'DD Mon' dates inside server-built labels (no-op for English).

        Weekday names go through gettext (msgids 'Monday'...'Sunday'); in Japanese 'TUE 10 Nov' -> '11/10(火)'
        and '09 Nov' -> '11/9'. Anything else is returned unchanged.
        """
        import re as _re
        text = str(value or '')
        try:
            from flask_babel import get_locale as _gl, gettext as _gt
            lang = str(_gl() or 'en')
        except Exception:
            return text
        if lang.startswith('en'):
            return text
        jp = lang.startswith('ja')
        short = {d[:3].upper(): _gt(d) for d in _DAYS}

        def _ds(m):  # 'TUE 10 Nov'
            mon = _MONTHS.index(m.group(3)) + 1
            return f"{mon}/{int(m.group(2))}({short[m.group(1).upper()][:1]})" if jp else m.group(0)
        text = _re.sub(r'\b(MON|TUE|WED|THU|FRI|SAT|SUN) (\d{1,2}) (' + '|'.join(_MONTHS) + r')\b', _ds, text, flags=_re.I)
        if jp:
            text = _re.sub(r'\b(\d{1,2}) (' + '|'.join(_MONTHS) + r')\b',
                           lambda m: f"{_MONTHS.index(m.group(2)) + 1}/{int(m.group(1))}", text)
        for d in _DAYS:
            text = _re.sub(r'\b' + d + r'\b', _gt(d), text)
        return text

    env.filters['loc_text'] = _loc_text

    # Expose feature_enabled(tenant, feature_id) to every template so nav
    # partials can gate links by module registry state (see
    # vessel_engine/modules/_registry.py). Set directly on the per-request
    # overlaid env rather than relying on app.jinja_env.globals, since this
    # overlay does not reliably inherit globals set on the parent env.
    from vessel_engine.modules import feature_enabled as _feature_enabled
    env.globals['feature_enabled'] = _feature_enabled

    from shared_backend.services.tenant_service import get_tenant_config
    try:
        config = get_tenant_config(g.tenant)
    except Exception:
        config = {}

    # ── Locale context (Flask-Babel integration) ────────────────────────────
    # These are safe no-ops when Flask-Babel is not yet installed or
    # when no translations have been compiled for the vessel yet.
    try:
        from flask_babel import get_locale as _get_locale
        _active_locale = str(_get_locale() or config.get('base_language', 'en'))
    except Exception:
        _active_locale = config.get('base_language', 'en') or 'en'

    context.setdefault('tenant', g.tenant)
    context.setdefault('config', config)
    # Locale flags surfaced to all vessel templates
    _base_lang = config.get('base_language', 'en') or 'en'
    # Scan for compiled locales; always fall back to base_language so the
    # selector renders immediately when allow_multilang is cast, even before
    # translations are compiled with compile_translations.sh.
    _compiled = _get_vessel_supported_locales(slug)
    _locales = _compiled if _compiled else [_base_lang]
    # Ensure base_language appears first if it isn't in compiled list
    if _base_lang not in _locales:
        _locales = [_base_lang] + _locales

    context.setdefault('vessel_current_locale', _active_locale)
    context.setdefault('vessel_allow_multilang', language_switcher_enabled(config.get('allow_multilang'), _locales))
    context.setdefault('vessel_base_language', _base_lang)
    context.setdefault('vessel_supported_locales', _locales)
    person = getattr(g, 'current_person', None)
    identity = getattr(g, 'current_identity', None)
    context.setdefault('current_person', person)
    context.setdefault('current_identity', identity)
    context.setdefault('nd_mode', is_nd_mode(person))
    if identity and _feature_enabled(g.tenant, 'multi_branch'):
        from vessel_engine.modules.multi_branch.web import branch_context
        context.setdefault('branch_context', branch_context())

    # ── User identity defaults ──────────────────────────────────────────────
    full_name = (person['full_name'] if person else '') or ''
    parts = full_name.split()
    initials = (
        (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2
        else (parts[0][:2].upper() if parts else '')
    )
    raw_avatar = (identity['avatar'] if identity else None) or ''
    active_role = (identity['identity_type'] if identity else None) or ''

    # Resolve char:N keys to their public URL for use in <img src>.
    # The raw key is preserved separately so the template can highlight the
    # active character button without a string-comparison against a full URL.
    # 'gradient' is a sentinel meaning "no image, show initials on a gradient" —
    # it must resolve to '' like the client-side resolveAvatarUrl()/6.10 fix does,
    # otherwise <img src="{{ current_user_avatar or '' }}"> renders src="gradient",
    # which the browser resolves to a real (404ing) /gradient request.
    if raw_avatar.startswith('char:') and raw_avatar[5:].isdigit():
        char_idx = int(raw_avatar[5:])
        resolved_avatar = (
            CHAR_AVATARS[char_idx]['url']
            if 0 <= char_idx < len(CHAR_AVATARS)
            else ''
        )
    elif raw_avatar == 'gradient':
        resolved_avatar = ''
    else:
        resolved_avatar = raw_avatar

    context.setdefault('current_user_name', full_name)
    context.setdefault('current_user_initials', initials)
    context.setdefault('current_user_email', (person['email'] if person else '') or '')
    context.setdefault('current_user_avatar', resolved_avatar)   # resolved URL (or '' / data URI)
    context.setdefault('current_user_avatar_raw', raw_avatar)    # raw DB value (char:N / data: / gradient / '')
    context.setdefault('current_user_bio', (identity['bio'] if identity else None) or '')
    context.setdefault('current_user_tint', ['#FFC629', '#E5A800'])
    context.setdefault('current_user_tint_idx', 0)
    is_owner = bool(identity and identity.get('is_owner'))
    # The original identity type (before any view-switch override) lets us keep
    # scene-switcher visible when an SM is previewing teacher/student view.
    original_type = getattr(g, 'original_identity_type', active_role)
    is_sm_admin = is_owner or is_admin_type(original_type)
    context.setdefault('current_user_identity', active_role)
    context.setdefault('current_role', active_role)
    context.setdefault('is_owner', is_owner)
    context.setdefault('is_stage_manager', is_admin_type(active_role))
    # Owners and stage managers can switch views; preserve that flag while previewing
    context.setdefault('is_sm_user', is_admin_type(active_role) or is_sm_admin)
    # What the CURRENT view should show. is_sm_user stays true while an owner/SM previews
    # teacher/student (so the switcher keeps working); view_as_sm follows the previewed role,
    # so menus and buttons match exactly what that user type sees.
    view_as_sm = active_role in ('stage_manager', 'owner', 'manager', '')
    context.setdefault('view_as_sm', view_as_sm)
    context.setdefault('view_as_teacher', active_role == 'teacher')
    context.setdefault('view_as_student', active_role == 'student')
    # Owners inherit unconditional finance visibility regardless of their identity
    # row's can_view_finances flag — avoids self-referential lock where an owner
    # must possess the flag before they can grant it to others.
    context.setdefault(
        'can_view_finances',
        bool((is_owner or (identity and identity.get('can_view_finances')))
             and not (identity and identity.get('previewing'))),
    )
    context.setdefault('view_can_finances', bool(view_as_sm and context.get('can_view_finances')))

    # ── Forced password change flag + inbox unread count ─────────────────────
    # Both read from the vessel DB keyed by person.email.  Bundled into one
    # try/except so a missing table (fresh vessel) silently falls back to 0/False.
    must_change       = False
    inbox_unread_init = 0
    if person and ('must_change_password' not in context or 'inbox_unread_count' not in context):
        try:
            from vessel_engine.db import _p, _db, get_inbox_unread_count
            p_prefix, vdb = _p(g.tenant), _db(g.tenant)
            client_row = fetch_one(
                f"SELECT must_change_password FROM {p_prefix}_clients WHERE email = ?",
                (person['email'],), db=vdb
            )
            must_change = bool(client_row and client_row.get('must_change_password'))
            # Unread count for the inbox badge — rendered server-side so the
            # badge is correct on first paint, before the JS poller fires.
            inbox_unread_init = get_inbox_unread_count(g.tenant, person['email'])
        except Exception:
            pass
    context.setdefault('must_change_password', must_change)
    # Expose to _inbox_btn.html — JS _badge() poller will keep it fresh after load
    context.setdefault('inbox_unread_count', inbox_unread_init)

    # ── Permissions ─────────────────────────────────────────────────────────
    # Tenant-aware default so every template gets the real value, not just
    # the 2-3 that call _build_bigyes_context() directly (see
    # vessel_engine/context.py: get_superadmin_emails/is_superadmin_email).
    from vessel_engine.context import is_superadmin_email as _is_superadmin_email
    _current_email = (person['email'] if person else '') or ''
    _tenant_for_perms = getattr(g, 'tenant', None)
    context.setdefault(
        'is_superadmin',
        _is_superadmin_email(_tenant_for_perms, _current_email) if _tenant_for_perms else False,
    )
    context.setdefault('superadmin_email', _current_email if context.get('is_superadmin') else '')
    context.setdefault('user', person)

    # ── Vessel-wide data defaults (routes override with real data) ───────────
    context.setdefault('shows', [])
    context.setdefault('shifts', [])
    context.setdefault('classes', [])
    context.setdefault('users', [])
    context.setdefault('performers', [])
    context.setdefault('students', [])
    context.setdefault('student_users', [])
    context.setdefault('mail_logs', [])
    context.setdefault('notifications', [])
    context.setdefault('logs', [])
    context.setdefault('active_classes', [])
    context.setdefault('future_classes', [])
    context.setdefault('past_classes', [])
    context.setdefault('week_days', [])

    # ── Stats defaults ───────────────────────────────────────────────────────
    context.setdefault('student_count', 0)
    context.setdefault('teacher_count', 0)
    context.setdefault('cast_cp', 0)
    context.setdefault('cast_mo', 0)
    context.setdefault('open_cnt', 0)
    context.setdefault('total_enrolled', 0)

    # ── Date/label defaults ──────────────────────────────────────────────────
    today = date.today()
    context.setdefault('today', today)              # date object — templates can call .isoformat()
    context.setdefault('today_label', today.strftime('%A, %B %-d'))
    context.setdefault('week_label', '')
    context.setdefault('month_label', today.strftime('%B %Y'))
    context.setdefault('next_week', '')
    context.setdefault('prev_week', '')
    context.setdefault('next_month_start', '')
    context.setdefault('prev_month_start', '')
    context.setdefault('week_start_monday', '')

    # ── View-state defaults ──────────────────────────────────────────────────
    context.setdefault('show_roster', False)
    context.setdefault('show_section', None)
    context.setdefault('filter_role', None)
    context.setdefault('filter_date_from', '')
    context.setdefault('filter_date_to', '')
    context.setdefault('filter_name', '')
    context.setdefault('preset_member', None)
    context.setdefault('terms', [])
    context.setdefault('show_assigned_ids', [])

    # ── Pre-serialised JSON blobs (used with | safe in templates) ────────────
    context.setdefault('classes_json', json.dumps([]))
    context.setdefault('shows_json', json.dumps([]))
    context.setdefault('shows_with_cast_json', json.dumps([]))
    context.setdefault('show_types_json', json.dumps([]))
    context.setdefault('all_students_json', json.dumps([]))
    context.setdefault('all_teachers_json', json.dumps([]))
    context.setdefault('cast_performers_json', json.dumps([]))
    context.setdefault('roster_json', json.dumps([]))
    context.setdefault('box_office_json', json.dumps({"cash_flow_24h": 0, "pipeline_total": 0, "overdue_invoices": 0, "shows": []}))
    context.setdefault('scene_library_json', json.dumps([]))
    context.setdefault('studio_schedule_json', json.dumps([]))
    context.setdefault('custom_spont_pools_json', json.dumps([]))
    context.setdefault('terms_json', json.dumps([]))
    nav_tints = [
        ['#FBBF24', '#F472B6'],
        ['#818CF8', '#FBBF24'],
        ['#34D399', '#FBBF24'],
        ['#FB7185', '#FBBF24'],
        ['#60A5FA', '#FBBF24'],
        ['#A78BFA', '#FBBF24'],
    ]
    context.setdefault('nav_tints_json', json.dumps(nav_tints))
    context.setdefault('char_avatars_json', json.dumps(CHAR_AVATARS))
    context.setdefault('char_avatars', CHAR_AVATARS)

    try:
        template = env.get_template(template_name)
    except TemplateNotFound as missing:   # this vessel type has no such page: not found, not a crash
        if missing.name != template_name:
            raise
        abort(404)
    return template.render(**context)
