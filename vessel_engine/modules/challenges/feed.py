"""Challenge feed: what one viewer's screen shows (open + recently closed challenges)."""
from datetime import datetime, timezone

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.challenges.db import get_challenge_responses, get_pending_challenges
from vessel_engine.modules.challenges.voting import voting_deadline, voting_is_open, winner_emails

FEED_LIMIT = 12
CHALLENGE_FIELDS = ('id', 'title', 'class_id', 'class_name', 'posted_by_name', 'created_at',
                    'expires_at', 'points', 'winner_name')


def _seconds_left(acceptance, now) -> int:
    """Seconds left in this viewer's 30-second answer window (0 if none or expired)."""
    if not acceptance or acceptance['responded']:
        return 0
    try:
        return max(0, int((datetime.fromisoformat(acceptance['response_due']) - now).total_seconds()))
    except ValueError:
        return 0


def _answers_for(tenant, challenge, viewer_email, visible, winners) -> list[dict]:
    """Answers with favourite counts; empty unless the viewer may see them."""
    if not visible:
        return []
    p, db = _p(tenant), _db(tenant)
    rating = fetch_one(f"SELECT response_id, is_favorite FROM {p}_challenge_ratings "
                       f"WHERE challenge_id = ? AND rater_email = ?", (challenge['id'], viewer_email), db=db)
    favourite_id = rating['response_id'] if rating and rating['is_favorite'] else None
    return [{
        'id': r['id'], 'name': r['student_name'], 'text': r['response_text'],
        'favorites': r['favorite_count'], 'mine': r['student_email'] == viewer_email,
        'favorited': r['id'] == favourite_id,
        'winner': r['student_email'] in winners,
    } for r in get_challenge_responses(tenant, challenge['id'])]


def _feed_entry(tenant, challenge, viewer_email, staff, now) -> dict:
    p, db = _p(tenant), _db(tenant)
    entry = {k: challenge[k] for k in CHALLENGE_FIELDS}
    entry['open'] = not challenge['is_resolved'] and challenge['expires_at'] > now.isoformat(timespec='seconds')
    acceptance = fetch_one(f"SELECT responded, response_due FROM {p}_challenge_acceptances "
                           f"WHERE challenge_id = ? AND student_email = ?", (challenge['id'], viewer_email), db=db)
    entry['accepted'] = acceptance is not None
    entry['responded'] = bool(acceptance and acceptance['responded'])
    entry['seconds_left'] = _seconds_left(acceptance, now)
    entry['total_responders'] = len(get_challenge_responses(tenant, challenge['id']))
    visible = staff or entry['responded'] or not entry['open']
    entry['voting_open'] = voting_is_open(challenge)
    entry['voting_ends_at'] = voting_deadline(challenge['expires_at'])
    entry['answers'] = _answers_for(tenant, challenge, viewer_email, visible, winner_emails(tenant, challenge))
    return entry


def challenge_feed(tenant: dict, viewer_email: str, class_ids=None, staff: bool = False,
                   limit: int = FEED_LIMIT) -> list[dict]:
    """Challenges for one viewer, newest first.

    class_ids None means every class (staff); a list limits to those classes (students).
    Answers show to staff, to students who have already answered, and to everyone once a
    challenge has closed, so nobody can peek before answering.
    """
    get_pending_challenges(tenant)  # lazily resolves expired challenges (winner + trophies)
    if class_ids is not None and not class_ids:
        return []
    p, db = _p(tenant), _db(tenant)
    # class_id '' = posted to all classes: every student enrolled somewhere sees it
    where = (f"WHERE (c.class_id IN ({','.join('?' * len(class_ids))}) OR c.class_id = '')"
             if class_ids is not None else "")
    rows = fetch_all(
        f"SELECT c.*, cl.name AS class_name FROM {p}_challenges c "
        f"LEFT JOIN {p}_classes cl ON cl.id = c.class_id {where} ORDER BY c.created_at DESC LIMIT ?",
        tuple(class_ids or ()) + (limit,), db=db)
    now = datetime.now(timezone.utc)
    return [_feed_entry(tenant, row, viewer_email, staff, now) for row in rows]
