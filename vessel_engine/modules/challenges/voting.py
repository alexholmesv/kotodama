"""Challenge voting: when voting ends and who wins.

Answers are open for the challenge's 48-hour window. Everyone (students and teachers) votes
for a favourite; voting stays open until a teacher closes it or VOTING_GRACE after the answer
window ends. The answer(s) with the most votes win. A tie means every tied answer wins and
every winner gets the points. A teacher never picks a winner.
"""
from datetime import datetime, timedelta, timezone

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p

VOTING_GRACE = timedelta(hours=24)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec='seconds')


def voting_deadline(expires_at: str) -> str:
    """ISO time voting ends on its own: the answer window plus the grace day."""
    return _iso(datetime.fromisoformat(expires_at) + VOTING_GRACE)


def voting_cutoff_now() -> str:
    """A challenge whose expires_at is at or before this has passed its voting deadline."""
    return _iso(datetime.now(timezone.utc) - VOTING_GRACE)


def voting_is_open(challenge: dict) -> bool:
    return not challenge['is_resolved'] and _iso(datetime.now(timezone.utc)) < voting_deadline(challenge['expires_at'])


def ensure_winners_table(tenant: dict) -> None:
    db, p = _db(tenant), _p(tenant)
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_challenge_winners ("
               f"challenge_id TEXT NOT NULL, email TEXT NOT NULL, name TEXT, PRIMARY KEY (challenge_id, email))")
    db.commit()


def winner_emails(tenant: dict, challenge: dict) -> set:
    """Everyone who won this challenge (co-winners included; older rows only have winner_email)."""
    ensure_winners_table(tenant)
    rows = fetch_all(f"SELECT email FROM {_p(tenant)}_challenge_winners WHERE challenge_id = ?",
                     (challenge['id'],), db=_db(tenant))
    found = {r['email'] for r in rows}
    if challenge['winner_email']:
        found.add(challenge['winner_email'])
    return found


def resolve(tenant: dict, challenge_id: str, force: bool = False) -> dict | None:
    """End voting and award the points; None when it is not time yet or nobody won.

    force=True is a teacher closing voting early. No votes cast means no winner and no points.
    """
    from vessel_engine.modules.challenges.db import _ensure_challenge_schema, get_challenge_responses
    _ensure_challenge_schema(tenant)
    ensure_winners_table(tenant)
    p, db = _p(tenant), _db(tenant)
    ch = fetch_one(f"SELECT * FROM {p}_challenges WHERE id = ? AND is_resolved = 0", (challenge_id,), db=db)
    if not ch:
        return None
    if not force and _iso(datetime.now(timezone.utc)) < voting_deadline(ch['expires_at']):
        return None
    responses = get_challenge_responses(tenant, challenge_id)
    top = max((r['favorite_count'] for r in responses), default=0)
    if top == 0:
        execute(f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?", (challenge_id,), db=db)
        return None
    winners = [r for r in responses if r['favorite_count'] == top]
    points = ch.get('points') or 20
    for w in winners:
        execute(f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE email = ?",
                (points, w['student_email']), db=db)
        execute(f"INSERT OR IGNORE INTO {p}_challenge_winners (challenge_id, email, name) VALUES (?,?,?)",
                (challenge_id, w['student_email'], w['student_name']), db=db)
    names = ', '.join(w['student_name'] for w in winners)
    execute(f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0, winner_email = ?, winner_name = ? WHERE id = ?",
            (winners[0]['student_email'], names, challenge_id), db=db)
    from vessel_engine.modules.trophy_scheme.exclusive import on_challenge_resolved  # Challenge Champion (no-op if off)
    on_challenge_resolved(tenant, challenge_id, [w['student_email'] for w in winners])
    return {'challenge_id': challenge_id, 'winner_email': winners[0]['student_email'], 'winner_name': names,
            'points_awarded': points, 'response': winners[0],
            'winners': [{'email': w['student_email'], 'name': w['student_name']} for w in winners]}
