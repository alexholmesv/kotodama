"""vessel_engine/routes/bigyes.py — BigYes-specific routes.

Covers:
  - /backstage/scene-library   — scene library page
  - /ensemble-room             — teacher ensemble room

Note: Challenge routes moved to vessel_engine/modules/challenges/routes.py
      Trophy routes moved to vessel_engine/modules/trophies/routes.py
      Show routes (/backstage/shows, show CRUD, ticket tiers, show finances
      stubs) moved to vessel_engine/modules/shows/routes.py (Phase 14.2).
      Scraper-backed sync endpoints (sync-classes, box-office/sync, sync-booking)
      live in schedule.py since they were placed there during the initial split.
"""

import json

from flask import g

from vessel_engine.auth import require_vessel_auth
from vessel_engine.context import DAYS_ORDER
from vessel_engine.db import (
    get_classes,
    get_clients_as_users,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp


# ---------------------------------------------------------------------------
# Page routes — Backstage
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/scene-library')
@require_vessel_auth
def backstage_scene_library():
    """Render the scene library page (prompt pool; BigYes's template ignores `prompts`)."""
    from vessel_engine.db import _db, _p
    from vessel_engine.db import scene_prompts as _sp
    from vessel_engine.routes.scene_library import vessel_seed_items as _seed_items
    try:
        prompts = _sp.list_prompts(_db(g.tenant), _p(g.tenant), with_owner=True)
        _pid = (g.current_person or {}).get('id')
        for _x in prompts:
            _x['can_change'] = _sp.can_change(g.current_identity, _pid, _x.get('created_by'))
            _x.pop('created_by', None)
    except Exception:
        prompts = []
    return render_vessel_template(
        'scene_library.html',
        prompts=prompts,
        can_seed=not prompts and _sp.can_change(g.current_identity, None, None) and bool(_seed_items()),
        categories_list=list(_sp.CATEGORIES),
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

    # Calendar data for the week/month views (sessions two months back to a year ahead).
    from vessel_engine.db.session_rsvps import get_calendar_sessions
    calendar_json = json.dumps({
        'classes': [{'id': c['id'], 'title': c['title'], 'day': c['schedule_day'],
                     'time': c['schedule_time']} for c in active_classes],
        'sessions': get_calendar_sessions(
            g.tenant, (_today - _td(days=62)).isoformat(), (_today + _td(days=366)).isoformat()),
    })

    try:
        from vessel_engine.db import _db as _sdb, _p as _sp_p, scene_prompts as _sp
        scene_prompts_json = json.dumps([x for x in _sp.list_prompts(_sdb(g.tenant), _sp_p(g.tenant), include_inactive=False)])
    except Exception:
        scene_prompts_json = '[]'

    return render_vessel_template(
        'ensemble_room.html',
        calendar_json=calendar_json,
        scene_prompts_json=scene_prompts_json,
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
