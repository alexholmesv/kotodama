"""Routes for Challenges feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('challenges') decorator.

Covers:
  - GET /api/challenge/pending    — pending challenges for current user
  - POST /api/challenge/post      — post a new challenge
  - POST /api/challenge/accept    — accept a challenge (start 30s timer)
  - POST /api/challenge/submit    — submit response within 30s window
  - GET /api/challenge/responses/<id> — fetch responses + ratings
  - POST /api/challenge/rate      — favourite/unfavourite a response
  - POST /api/challenge/resolve/<id> — resolve winner (≥48h elapsed)
  - GET /api/challenge/debug      — diagnostic endpoint (dump schema + state)
  - POST /api/challenge/deploy    — post challenge to class (Ensemble Room)
  - POST /api/challenge/close/<id> — teacher closes challenge
  - POST /api/challenge/delete/<id> — delete challenge and responses
"""

from datetime import datetime, timezone

from flask import g, jsonify, request
from database import fetch_one
from vessel_engine.auth import require_vessel_auth
from vessel_engine.db import _db, _p, log_action
from vessel_engine.db.bigyes.trophies import _check_and_award_trophies
from vessel_engine.modules import require_feature
from vessel_engine.modules.challenges.db import (
    accept_challenge,
    close_challenge,
    delete_challenge,
    get_challenge_responses,
    get_pending_challenges,
    post_challenge,
    rate_challenge_response,
    resolve_challenge_winner,
    submit_challenge_response,
)
from vessel_engine.modules.challenges.feed import challenge_feed
from vessel_engine.modules.challenges.voting import voting_is_open
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


def _effective_staff() -> bool:
    """Teacher / stage manager / owner for the CURRENT view (an owner previewing Student is not staff)."""
    ident = g.current_identity or {}
    kind = (ident.get('identity_type') or '').strip().lower()
    if kind in ('teacher', 'stage_manager', 'manager', 'owner'):
        return True
    if kind == 'student':
        return False
    return bool(ident.get('is_owner'))


def _forbid():
    return jsonify({"ok": False, "error": "Teachers only."}), 403


# ── Challenge API Endpoints ───────────────────────────────────────────────────

@vessel_bp.route('/api/challenge/pending', methods=['GET'])
@require_vessel_auth
@require_feature('challenges')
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


@vessel_bp.route('/api/challenge/feed', methods=['GET'])
@require_vessel_auth
@require_feature('challenges')
def api_challenge_feed():
    """Open + recently closed challenges for the current view (students: only their classes)."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "challenges": [], "staff": False})
    staff = _effective_staff()
    class_ids = None
    if not staff:
        p, db = _p(g.tenant), _db(g.tenant)
        class_ids = [r['class_id'] for r in db.execute(
            f"SELECT e.class_id FROM {p}_enrollments e JOIN {p}_clients c ON c.id = e.client_id "
            f"WHERE c.email = ?", (person['email'],)).fetchall()]
    return jsonify({"ok": True, "staff": staff,
                    "challenges": challenge_feed(g.tenant, person['email'], class_ids, staff)})


@vessel_bp.route('/api/challenge/post', methods=['POST'])
@require_vessel_auth
@require_feature('challenges')
def api_challenge_post():
    """Post a new challenge (teacher / stage manager only).

    Expects JSON: {title, description (opt), class_id, points (opt, default 20)}.

    Returns:
        JSON {ok, challenge_id}.
    """
    if not _effective_staff():
        return _forbid()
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
@require_feature('challenges')
def api_challenge_accept():
    """Accept a challenge — start the 30-second response timer.

    Expects JSON: {challenge_id}.

    Returns:
        JSON {ok, seconds_left}.
    """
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
@require_feature('challenges')
def api_challenge_submit():
    """Submit a response for an accepted challenge (within the 30s window).

    Expects JSON: {challenge_id, response_text}.

    Response text is **not logged** (GDPR content-minimisation — private
    creative expression).

    Returns:
        JSON {ok}.
    """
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
@require_feature('challenges')
def api_challenge_get_responses(challenge_id):
    """Return all responses for a challenge, with rating info.

    Returns:
        JSON {ok, responses: [...]}.
    """
    return jsonify({"ok": True, "responses": get_challenge_responses(g.tenant, challenge_id)})


@vessel_bp.route('/api/challenge/rate', methods=['POST'])
@require_vessel_auth
@require_feature('challenges')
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
    p, db = _p(g.tenant), _db(g.tenant)
    resp = db.execute(f"SELECT student_email FROM {p}_challenge_responses WHERE id = ? AND challenge_id = ?",
                      (response_id, challenge_id)).fetchone()
    if not resp:
        return jsonify({"ok": False, "error": "That answer is gone."}), 404
    if resp['student_email'] == person['email']:
        return jsonify({"ok": False, "error": "You can't favourite your own answer."}), 400
    if not _effective_staff() and not db.execute(
            f"SELECT 1 FROM {p}_challenge_responses WHERE challenge_id = ? AND student_email = ?",
            (challenge_id, person['email'])).fetchone():
        return jsonify({"ok": False, "error": "Answer first, then you can favourite."}), 403
    chal = db.execute(f"SELECT * FROM {p}_challenges WHERE id = ?", (challenge_id,)).fetchone()
    if not chal or not voting_is_open(dict(chal)):
        return jsonify({"ok": False, "error": "Voting is closed for this challenge."}), 403
    ok = rate_challenge_response(g.tenant, challenge_id, person['email'], response_id, bool(is_favorite))
    return jsonify({"ok": ok})


@vessel_bp.route('/api/challenge/resolve/<challenge_id>', methods=['POST'])
@require_vessel_auth
@require_feature('challenges')
def api_challenge_resolve(challenge_id):
    """Manually resolve a challenge — picks winner by most favourites.

    Only works when ≥ 48 h have elapsed since creation.

    Returns:
        JSON {ok, winner}.
    """
    result = resolve_challenge_winner(g.tenant, challenge_id)
    if not result:
        return jsonify({"ok": False, "error": "Cannot resolve yet or no responses"}), 400

    for w in result['winners']:
        _check_and_award_trophies(g.tenant, w['email'])

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'challenge_resolved',
               f'Challenge {challenge_id} resolved — winner: {result.get("winner_name", result["winner_email"])}',
               request.remote_addr)
    return jsonify({"ok": True, "winner": result})


@vessel_bp.route('/api/challenge/debug', methods=['GET'])
@require_vessel_auth
@require_feature('challenges')
def api_challenge_debug():
    """Diagnostic endpoint: dump raw challenge table state.

    Returns schema columns, all recent challenges, and the live (unresolved,
    unexpired) subset so stage managers can diagnose timing issues.
    """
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
@require_feature('challenges')
def api_challenge_deploy():
    """Deploy (post) a challenge to a class from the Ensemble Room.

    Expects JSON: {prompt (or title), class_id, points (opt, default 20)}.

    Returns:
        JSON {ok, challenge_id, prompt}.
    """
    if not _effective_staff():
        return _forbid()
    data        = request.get_json(silent=True) or {}
    title       = (data.get('prompt') or data.get('title') or '').strip()
    description = title
    class_id    = (data.get('class_id') or '').strip()

    if not title:
        return jsonify({'ok': False, 'error': 'prompt required'}), 400
    if not class_id:
        return jsonify({'ok': False, 'error': 'class_id required'}), 400
    if class_id == 'all':
        class_id = ''  # empty class_id = every enrolled student sees it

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
@require_feature('challenges')
def api_challenge_close(challenge_id):
    """Teacher manually closes a challenge.

    Attempts to resolve the winner first.  Falls back to a plain close
    (is_resolved=1, is_active=0) when there are no responses.

    Returns:
        JSON {ok, winner (if resolved) | closed: bool}.
    """
    if not _effective_staff():
        return _forbid()
    result = resolve_challenge_winner(g.tenant, challenge_id, force=True)
    if result:
        for w in result['winners']:
            _check_and_award_trophies(g.tenant, w['email'])
        ae, an, ar = _actor()
        log_action(g.tenant, ae, an, ar, 'challenge_closed',
                   f'Challenge {challenge_id} closed — winner: {result.get("winner_name")}', request.remote_addr)
        return jsonify({"ok": True, "winner": result})
    ok = close_challenge(g.tenant, challenge_id)
    return jsonify({"ok": True, "closed": ok})


@vessel_bp.route('/api/challenge/delete/<challenge_id>', methods=['POST'])
@require_vessel_auth
@require_feature('challenges')
def api_challenge_delete(challenge_id):
    """Delete a challenge and all associated responses.

    Returns:
        JSON {ok}.
    """
    if not _effective_staff():
        return _forbid()
    ok = delete_challenge(g.tenant, challenge_id)
    if ok:
        ae, an, ar = _actor()
        log_action(g.tenant, ae, an, ar, 'challenge_deleted', f'Challenge {challenge_id} deleted', request.remote_addr)
    return jsonify({"ok": ok})
