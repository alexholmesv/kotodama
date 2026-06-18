"""vessel_engine/routes/bigyes.py — BigYes-specific routes.

Covers:
  - /backstage/shows           — show management page
  - /backstage/scene-library   — scene library page
  - /ensemble-room             — teacher ensemble room
  - /api/backstage/shows       — shows listing JSON
  - /api/show/*                — show CRUD + finances stubs + ticket-tier stubs
  - /api/trophies[/all]        — trophy system

Note: Challenge routes moved to vessel_engine/modules/challenges/routes.py
      Scraper-backed sync endpoints (sync-classes, box-office/sync, sync-booking)
      live in schedule.py since they were placed there during the initial split.
"""

import json
import uuid as _uuid_mod
from datetime import datetime, timezone

from flask import current_app, g, jsonify, request

from database import fetch_one
from vessel_engine.auth import require_vessel_auth
from vessel_engine.context import DAYS_ORDER, _build_bigyes_context
from vessel_engine.db import (
    _check_and_award_trophies,
    create_show,
    delete_all_shows,
    delete_show,
    get_all_trophies,
    get_classes,
    get_clients_as_users,
    get_shows,
    get_student_trophies,
    log_action,
    update_show,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


# ---------------------------------------------------------------------------
# Page routes — Backstage
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/shows')
@require_vessel_auth
def backstage_shows():
    """Render the BigYes show management page.

    Builds a shows-with-cast JSON blob for the bookings panel.  Falls back
    gracefully when the ``<p>_show_cast`` table does not yet exist.
    """
    from database import fetch_all as _fetch_all
    from vessel_engine.db import _db, _p, _table_exists

    ctx = _build_bigyes_context(
        g.tenant,
        show_roster=False,
        show_section='shows_bookings',
        active_page='shows',
    )
    p, db = _p(g.tenant), _db(g.tenant)

    shows_with_cast = []
    for show in ctx.get('shows', []):
        cast = []
        if _table_exists(db, f'{p}_show_cast'):
            rows = _fetch_all(
                f"SELECT sc.performer_id, c.full_name "
                f"FROM {p}_show_cast sc LEFT JOIN {p}_clients c ON c.id = sc.performer_id "
                f"WHERE sc.show_id = ?",
                (show['id'],), db=db,
            )
            cast = [{'id': r['performer_id'], 'name': r['full_name'] or ''} for r in rows]
        shows_with_cast.append({**dict(show), 'cast': cast})

    ctx['shows_with_cast_json'] = json.dumps(shows_with_cast)
    return render_vessel_template('admin.html', **ctx)


@vessel_bp.route('/backstage/scene-library')
@require_vessel_auth
def backstage_scene_library():
    """Render the BigYes scene library page."""
    return render_vessel_template(
        'scene_library.html',
        scenes=[],
        items=[],
        categories=[],
        counts={},
        active_page='scene_library',
    )


# ---------------------------------------------------------------------------
# Page route — Ensemble Room (teacher view)
# ---------------------------------------------------------------------------

@vessel_bp.route('/ensemble-room')
@require_vessel_auth
def ensemble_room():
    """Render the teacher Ensemble Room with live enrollment data per class.

    Shapes raw classes into the object structure ensemble_room.html expects,
    builds a week-grid anchored to today, and serialises everything to JSON
    so the Alpine/vanilla-JS layer can work offline after first load.
    """
    raw_classes  = get_classes(g.tenant, include_inactive=True)
    all_clients  = get_clients_as_users(g.tenant)

    # enrollment_map: class_id -> shaped student list
    enrollment_map: dict = {}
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

    def _shape(c: dict) -> dict:
        day   = c['schedule_day']  or ''
        time_ = c['schedule_time'] or ''
        sched = f"{day} {time_}".strip() or 'TBD'
        return {
            'id':            c['id'],
            'title':         c['name'],
            'name':          c['name'],
            'sched':         sched,
            'cap':           c['capacity'] or 0,
            'term':          'Spring 2026',
            'room':          '',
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
    past_classes   = [c for c in shaped if c.get('is_active') not in (1, '1', True)]

    from datetime import date as _date, timedelta as _td
    _today      = _date.today()
    _week_start = _today - _td(days=_today.weekday())
    _day_idx    = {d: i for i, d in enumerate(DAYS_ORDER)}

    week_days = []
    for d in DAYS_ORDER:
        day_date = _week_start + _td(days=_day_idx[d])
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

    # Recent challenges for teacher review panel
    recent_challenges: list[dict] = []
    try:
        from vessel_engine.db import _db, _p
        _pre, _vdb = _p(g.tenant), _db(g.tenant)
        rows = _vdb.execute(
            f"SELECT id, title, prompt, posted_by_name, class_id, created_at "
            f"FROM {_pre}_challenges ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
        for r in rows:
            title = r['title'] or r['prompt'] or ''
            recent_challenges.append({
                'id':             r['id']             or '',
                'title':          title,
                'prompt':         title,
                'posted_by_name': r['posted_by_name'] or '',
                'class_id':       r['class_id']       or '',
                'created_at':     r['created_at']     or '',
            })
    except Exception:
        pass  # challenges table may not exist yet on all vessels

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
# API — Shows listing
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/backstage/shows')
@require_vessel_auth
def api_shows_list():
    """Return all shows for the current tenant as a JSON array."""
    shows = get_shows(g.tenant)
    return jsonify({"ok": True, "shows": [dict(s) for s in shows]})


# ---------------------------------------------------------------------------
# API — Show CRUD
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/create', methods=['POST'])
@require_vessel_auth
def api_show_create():
    """Create a new show.

    Expects JSON: {title, day (opt), time (opt), show_type_id (opt),
                   date (opt), cost (opt), capacity (opt), cast_ids (opt)}.

    Returns:
        JSON {ok, show_id}.
    """
    data  = request.get_json(silent=True) or {}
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
    """Update mutable fields on a show.

    Expects JSON with any subset of: {title, day, time, show_type_id, date,
    cost, capacity, tickets_sold, revenue_override}.

    Returns:
        JSON {ok}.
    """
    data   = request.get_json(silent=True) or {}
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
    """Delete a single show and log the action.

    Returns:
        JSON {ok}.
    """
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'show_deleted', f'Show {show_id} deleted', request.remote_addr)
    delete_show(g.tenant, show_id)
    return jsonify({"ok": True})


@vessel_bp.route('/api/shows/delete-all', methods=['POST'])
@require_vessel_auth
def api_shows_delete_all():
    """Delete every show for the current tenant.

    Returns:
        JSON {ok, deleted: int}.
    """
    count = delete_all_shows(g.tenant)
    return jsonify({"ok": True, "deleted": count})


# ---------------------------------------------------------------------------
# API — Show finances + ticket tiers (stubs)
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/show/<show_id>/finances', methods=['GET'])
@require_vessel_auth
def api_show_finances(show_id):
    """Return fee ledger entries for a show (stub)."""
    return jsonify({"ok": True, "entries": [], "total": 0})


@vessel_bp.route('/api/show/<show_id>/finances/fee', methods=['POST'])
@require_vessel_auth
def api_show_finances_fee(show_id):
    """Add an ad-hoc fee line to a show (stub — returns synthesised object).

    Expects JSON: {title, fee_amount}.

    Returns:
        JSON {ok, fee}.
    """
    data = request.get_json(silent=True) or {}
    fee  = {
        "id":         str(_uuid_mod.uuid4()),
        "title":      (data.get('title') or '').strip(),
        "fee_amount": float(data.get('fee_amount') or 0),
    }
    return jsonify({"ok": True, "fee": fee})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers', methods=['GET'])
@require_vessel_auth
def api_show_ticket_tiers(show_id):
    """Return ticket tiers for a show (stub)."""
    return jsonify({"ok": True, "tiers": []})


@vessel_bp.route('/api/show/<show_id>/ticket-tiers/add', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tiers_add(show_id):
    """Add a ticket tier to a show (stub — returns synthesised object).

    Expects JSON: {label, price, capacity}.

    Returns:
        JSON {ok, tier}.
    """
    data = request.get_json(silent=True) or {}
    tier = {
        "id":       str(_uuid_mod.uuid4()),
        "label":    (data.get('label') or 'Standard').strip(),
        "price":    float(data.get('price') or 0),
        "capacity": int(data.get('capacity') or 0),
        "sold":     0,
    }
    return jsonify({"ok": True, "tier": tier})


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/update', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_update(tier_id):
    """Update a ticket tier (stub)."""
    return jsonify({"ok": True})


@vessel_bp.route('/api/show/ticket-tier/<tier_id>/delete', methods=['POST'])
@require_vessel_auth
def api_show_ticket_tier_delete(tier_id):
    """Delete a ticket tier (stub)."""
    return jsonify({"ok": True})


@vessel_bp.route('/api/finances/fee/delete/<fee_id>', methods=['POST'])
@require_vessel_auth
def api_finances_fee_delete(fee_id):
    """Delete a finances fee entry (stub)."""
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Trophy / achievement system
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/trophies', methods=['GET'])
@require_vessel_auth
def api_trophies():
    """Return all trophies earned by the current student.

    Eagerly evaluates award criteria so any newly earned trophies appear
    immediately on page load.

    Returns:
        JSON {ok, trophies: [...]}.
    """
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "trophies": []})
    _check_and_award_trophies(g.tenant, person['email'])
    return jsonify({"ok": True, "trophies": get_student_trophies(g.tenant, person['email'])})


@vessel_bp.route('/api/trophies/all', methods=['GET'])
@require_vessel_auth
def api_trophies_all():
    """Return all trophy definitions with earned-count statistics.

    Returns:
        JSON {ok, trophies: [...]}.
    """
    return jsonify({"ok": True, "trophies": get_all_trophies(g.tenant)})
