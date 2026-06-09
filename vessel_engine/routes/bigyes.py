"""vessel_engine/routes/bigyes.py — BigYes-specific routes.

Covers:
  - /backstage/shows           — show management page
  - /backstage/scene-library   — scene library page
  - /ensemble-room             — teacher ensemble room
  - /api/backstage/shows       — shows listing JSON
  - /api/show/*                — show CRUD + finances stubs + ticket-tier stubs
  - /api/challenge/*           — challenge post / accept / submit / rate / resolve
  - /api/trophies[/all]        — trophy system

Note: scraper-backed sync endpoints (sync-classes, box-office/sync, sync-booking)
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
    accept_challenge,
    close_challenge,
    create_show,
    delete_challenge,
    delete_all_shows,
    delete_show,
    get_all_trophies,
    get_challenge_responses,
    get_classes,
    get_clients_as_users,
    get_pending_challenges,
    get_shows,
    get_student_trophies,
    log_action,
    post_challenge,
    rate_challenge_response,
    resolve_challenge_winner,
    submit_challenge_response,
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
# API — Challenge system
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/challenge/pending', methods=['GET'])
@require_vessel_auth
def api_challenge_pending():
    """Return pending challenges for the current user.

    Optional query param: ``class_id`` — filter to a specific class.
    Lazy-resolves any expired unresolved challenges before returning.

    Returns:
        JSON {ok, challenges: [...]}.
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
    """Post a new challenge (teacher / stage manager only).

    Expects JSON: {title, description (opt), class_id, points (opt, default 20)}.

    Returns:
        JSON {ok, challenge_id}.
    """
    data        = request.get_json(silent=True) or {}
    title       = (data.get('title')       or '').strip()
    description = (data.get('description') or '').strip()
    class_id    = (data.get('class_id')    or '').strip()
    if not title:
        return jsonify({"ok": False, "error": "title required"}), 400
    points = int(data.get('points', 20))
    person = g.current_person
    ch_id  = post_challenge(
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
    """Accept a challenge — start the 30-second response timer.

    Expects JSON: {challenge_id}.

    Returns:
        JSON {ok, seconds_left}.
    """
    from vessel_engine.db import _db, _p

    data         = request.get_json(silent=True) or {}
    challenge_id = (data.get('challenge_id') or '').strip()
    if not challenge_id:
        return jsonify({"ok": False, "error": "challenge_id required"}), 400

    person = g.current_person
    client = fetch_one(
        f"SELECT full_name FROM {_p(g.tenant)}_clients WHERE email = ?",
        (person['email'],), db=_db(g.tenant),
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
    """Submit a response for an accepted challenge (within the 30s window).

    Expects JSON: {challenge_id, response_text}.

    Response text is **not logged** (GDPR content-minimisation — private
    creative expression).

    Returns:
        JSON {ok}.
    """
    from vessel_engine.db import _db, _p

    data          = request.get_json(silent=True) or {}
    challenge_id  = (data.get('challenge_id')  or '').strip()
    response_text = (data.get('response_text') or '').strip()

    if not challenge_id or not response_text:
        return jsonify({'ok': False, 'error': 'challenge_id and response_text required'}), 400

    person = g.current_person
    client = fetch_one(
        f"SELECT full_name FROM {_p(g.tenant)}_clients WHERE email = ?",
        (person['email'],), db=_db(g.tenant),
    )
    student_name = client['full_name'] if client else person.get('full_name', 'Student')

    ok = submit_challenge_response(g.tenant, challenge_id, person['email'], student_name, response_text)
    if not ok:
        return jsonify({"ok": False, "error": "Not accepted, already responded, or response window expired (30s)"}), 400

    # Potentially unlock new trophies after response submission
    _check_and_award_trophies(g.tenant, person['email'])

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_submitted',
               f'{student_name} submitted response to challenge {challenge_id}', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/challenge/responses/<challenge_id>', methods=['GET'])
@require_vessel_auth
def api_challenge_get_responses(challenge_id):
    """Return all responses for a challenge, with rating info.

    Returns:
        JSON {ok, responses: [...]}.
    """
    return jsonify({"ok": True, "responses": get_challenge_responses(g.tenant, challenge_id)})


@vessel_bp.route('/api/challenge/rate', methods=['POST'])
@require_vessel_auth
def api_challenge_rate():
    """Favourite / un-favourite a challenge response.

    Expects JSON: {challenge_id, response_id, is_favorite (opt, default True)}.

    Returns:
        JSON {ok}.
    """
    data         = request.get_json(silent=True) or {}
    challenge_id = (data.get('challenge_id') or '').strip()
    response_id  = (data.get('response_id')  or '').strip()
    is_favorite  = data.get('is_favorite', True)

    if not challenge_id or not response_id:
        return jsonify({"ok": False, "error": "challenge_id and response_id required"}), 400

    person = g.current_person
    ok = rate_challenge_response(g.tenant, challenge_id, person['email'], response_id, bool(is_favorite))
    return jsonify({"ok": ok})


@vessel_bp.route('/api/challenge/resolve/<challenge_id>', methods=['POST'])
@require_vessel_auth
def api_challenge_resolve(challenge_id):
    """Manually resolve a challenge — picks winner by most favourites.

    Only works when ≥ 48 h have elapsed since creation.

    Returns:
        JSON {ok, winner}.
    """
    result = resolve_challenge_winner(g.tenant, challenge_id)
    if not result:
        return jsonify({"ok": False, "error": "Cannot resolve yet or no responses"}), 400

    _check_and_award_trophies(g.tenant, result['winner_email'])

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_resolved',
               f'Challenge {challenge_id} resolved — winner: {result.get("winner_name", result["winner_email"])}',
               request.remote_addr)
    return jsonify({"ok": True, "winner": result})


@vessel_bp.route('/api/challenge/debug', methods=['GET'])
@require_vessel_auth
def api_challenge_debug():
    """Diagnostic endpoint: dump raw challenge table state.

    Returns schema columns, all recent challenges, and the live (unresolved,
    unexpired) subset so stage managers can diagnose timing issues.
    """
    from vessel_engine.db import _db, _p

    p, db = _p(g.tenant), _db(g.tenant)
    cols  = [row[1] for row in db.execute(f"PRAGMA table_info({p}_challenges)")]
    now   = datetime.now(timezone.utc).isoformat(timespec='seconds')

    all_rows = db.execute(
        f"SELECT id, title, class_id, expires_at, is_resolved, created_at "
        f"FROM {p}_challenges ORDER BY created_at DESC LIMIT 10"
    ).fetchall()

    try:
        live = db.execute(
            f"SELECT id, title, class_id, expires_at, is_resolved "
            f"FROM {p}_challenges "
            f"WHERE is_resolved = 0 AND expires_at > ? "
            f"ORDER BY created_at DESC",
            (now,)
        ).fetchall()
    except Exception as exc:
        live = [{"error": str(exc)}]

    return jsonify({
        "ok":          True,
        "now":         now,
        "person_email": g.current_person.get("email", "") if g.current_person else "",
        "columns":     cols,
        "all_count":   len(all_rows),
        "all":         [dict(r) for r in all_rows],
        "live_count":  len(live),
        "live":        [dict(r) if hasattr(r, 'keys') else r for r in live],
    })


@vessel_bp.route('/api/challenge/deploy', methods=['POST'])
@require_vessel_auth
def api_challenge_deploy():
    """Deploy (post) a challenge to a class from the Ensemble Room.

    Expects JSON: {prompt (or title), class_id, points (opt, default 20)}.

    Returns:
        JSON {ok, challenge_id, prompt}.
    """
    data        = request.get_json(silent=True) or {}
    title       = (data.get('prompt') or data.get('title') or '').strip()
    description = title
    class_id    = (data.get('class_id') or '').strip()

    if not title:
        return jsonify({'ok': False, 'error': 'prompt required'}), 400
    if not class_id:
        return jsonify({'ok': False, 'error': 'class_id required'}), 400

    points = int(data.get('points', 20))
    person = g.current_person
    ch_id  = post_challenge(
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

    Attempts to resolve the winner first.  Falls back to a plain close
    (is_resolved=1, is_active=0) when there are no responses.

    Returns:
        JSON {ok, winner (if resolved) | closed: bool}.
    """
    result = resolve_challenge_winner(g.tenant, challenge_id)
    if result:
        _check_and_award_trophies(g.tenant, result['winner_email'])
        return jsonify({"ok": True, "winner": result})
    ok = close_challenge(g.tenant, challenge_id)
    return jsonify({"ok": True, "closed": ok})


@vessel_bp.route('/api/challenge/delete/<challenge_id>', methods=['POST'])
@require_vessel_auth
def api_challenge_delete(challenge_id):
    """Delete a challenge and all associated responses.

    Returns:
        JSON {ok}.
    """
    ok = delete_challenge(g.tenant, challenge_id)
    return jsonify({"ok": ok})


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
