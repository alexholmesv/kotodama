# ── BigYes — Challenges Domain ────────────────────────────────────────────────
# LONG: schema bootstrap is multi-table DDL with migration loops; functions are
#       self-contained — see each function's docstring for scope.
"""Challenge lifecycle for the BigYes vessel.

Covers: schema bootstrap (challenges, acceptances, responses, ratings tables),
posting, accepting, submitting responses, peer ratings, winner resolution,
manual close, and deletion.
"""
import uuid
from datetime import datetime, timezone, timedelta

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p


# ── Schema Bootstrap ──────────────────────────────────────────────────────────

def _ensure_challenge_schema(tenant: dict) -> None:
    """Create the challenge system tables and run additive migrations.

    Creates four tables if absent: {p}_challenges, {p}_challenge_acceptances,
    {p}_challenge_responses, {p}_challenge_ratings. Each table also receives
    additive ALTER TABLE migrations that rescue schemas created by earlier
    barebones CREATE TABLE statements (e.g. api_class_challenge_responses).

    Args:
        tenant: Vessel tenant dict.
    """
    # LONG: multi-table DDL + per-table migration loops — unavoidable for
    #       backward-compatible schema management in SQLite.
    p, db = _p(tenant), _db(tenant)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenges (
            id             TEXT PRIMARY KEY,
            title          TEXT NOT NULL,
            description    TEXT NOT NULL DEFAULT '',
            posted_by      TEXT NOT NULL,
            posted_by_name TEXT NOT NULL,
            class_id       TEXT NOT NULL DEFAULT '',
            points         INTEGER NOT NULL DEFAULT 20,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at     TIMESTAMP NOT NULL,
            is_resolved    INTEGER NOT NULL DEFAULT 0,
            is_active      INTEGER NOT NULL DEFAULT 1,
            winner_email   TEXT,
            winner_name    TEXT
        )
    """)
    # Rescue barebones schemas that may be missing columns
    for col, col_type, default in [
        ('title',          'TEXT',    "''"),
        ('description',    'TEXT',    "''"),
        ('posted_by',      'TEXT',    "''"),
        ('posted_by_name', 'TEXT',    "''"),
        ('class_id',       'TEXT',    "''"),
        ('points',         'INTEGER', '20'),
        # SQLite does not allow function expressions in ADD COLUMN defaults;
        # post_challenge() always supplies an explicit value so NULL is safe.
        ('created_at',     'TIMESTAMP', None),
        ('expires_at',     'TIMESTAMP', None),
        ('is_resolved',    'INTEGER', '0'),
        ('is_active',      'INTEGER', '1'),
        ('winner_email',   'TEXT',    None),
        ('winner_name',    'TEXT',    None),
    ]:
        try:
            if default is not None:
                db.execute(
                    f"ALTER TABLE {p}_challenges ADD COLUMN {col} {col_type} DEFAULT {default}"
                )
            else:
                db.execute(f"ALTER TABLE {p}_challenges ADD COLUMN {col} {col_type}")
        except Exception:
            pass  # column already present

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_acceptances (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            student_email TEXT NOT NULL,
            student_name  TEXT NOT NULL,
            accepted_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            response_due  TIMESTAMP NOT NULL,
            responded     INTEGER NOT NULL DEFAULT 0
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_responses (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            student_email TEXT NOT NULL,
            student_name  TEXT NOT NULL,
            response_text TEXT NOT NULL DEFAULT '',
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Migrate columns missing from barebones table (student_id/submitted_at variant)
    for col, col_type, default in [
        ('student_email', 'TEXT',      "''"),
        ('student_name',  'TEXT',      "''"),
        ('created_at',    'TIMESTAMP', None),
    ]:
        try:
            if default is not None:
                db.execute(
                    f"ALTER TABLE {p}_challenge_responses "
                    f"ADD COLUMN {col} {col_type} DEFAULT {default}"
                )
            else:
                db.execute(
                    f"ALTER TABLE {p}_challenge_responses ADD COLUMN {col} {col_type}"
                )
        except Exception:
            pass

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_challenge_ratings (
            id            TEXT PRIMARY KEY,
            challenge_id  TEXT NOT NULL REFERENCES {p}_challenges(id),
            response_id   TEXT NOT NULL REFERENCES {p}_challenge_responses(id),
            rater_email   TEXT NOT NULL,
            is_favorite   INTEGER NOT NULL DEFAULT 0,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(challenge_id, rater_email)
        )
    """)
    db.commit()


# ── Queries ───────────────────────────────────────────────────────────────────

def get_pending_challenges(tenant: dict, student_email: str = None,
                           class_id: str = '') -> list[dict]:
    """Return all unresolved, non-expired challenges for a class.

    Performs lazy resolution: any challenge whose expires_at has passed but is
    still marked unresolved is resolved (winner chosen) before the list is built.

    Each challenge dict includes: id, title, description, points,
    posted_by_name, created_at, expires_at, class_id, total_responders, and
    (when student_email given) accepted, responded, user_rated booleans.

    Args:
        tenant:        Vessel tenant dict.
        student_email: Optional — adds per-student acceptance/response flags.
        class_id:      Optional — limits results to this class.
    Returns:
        List of challenge dicts, newest first.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')

    # Lazy resolution: close expired-but-still-open challenges
    expired = fetch_all(
        f"SELECT id FROM {p}_challenges WHERE is_resolved = 0 AND expires_at <= ?",
        (now,), db=db
    )
    for row in expired:
        result = resolve_challenge_winner(tenant, row['id'])
        if result is None:
            execute(
                f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?",
                (row['id'],), db=db
            )

    if class_id:
        challenges = fetch_all(
            f"SELECT * FROM {p}_challenges "
            f"WHERE is_resolved = 0 AND expires_at > ? AND class_id = ? "
            f"ORDER BY created_at DESC",
            (now, class_id), db=db
        )
    else:
        challenges = fetch_all(
            f"SELECT * FROM {p}_challenges WHERE is_resolved = 0 AND expires_at > ? "
            f"ORDER BY created_at DESC",
            (now,), db=db
        )

    result = []
    for ch in challenges:
        d = dict(ch)
        row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_responses WHERE challenge_id = ?",
            (ch['id'],), db=db
        )
        d['total_responders'] = row['cnt'] if row else 0

        if student_email:
            acc = fetch_one(
                f"SELECT * FROM {p}_challenge_acceptances "
                f"WHERE challenge_id = ? AND student_email = ?",
                (ch['id'], student_email), db=db
            )
            d['accepted'] = acc is not None
            d['responded'] = bool(acc and acc['responded']) if acc else False
            rat = fetch_one(
                f"SELECT id FROM {p}_challenge_ratings "
                f"WHERE challenge_id = ? AND rater_email = ?",
                (ch['id'], student_email), db=db
            )
            d['user_rated'] = rat is not None
        else:
            d['accepted'] = False
            d['responded'] = False
            d['user_rated'] = False

        result.append(d)
    return result


def get_all_challenges(tenant: dict, limit: int = 50) -> list[dict]:
    """Return all challenges (resolved and unresolved), newest first.

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of challenge row dicts.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_challenges ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db
    )


# ── Lifecycle ─────────────────────────────────────────────────────────────────

def post_challenge(tenant: dict, title: str, description: str,
                   posted_by: str, posted_by_name: str,
                   points: int = 20, expires_hours: int = 48,
                   class_id: str = '') -> str:
    """Post a new challenge scoped to a class.

    Args:
        tenant:          Vessel tenant dict.
        title:           Challenge prompt shown to students.
        description:     Extended description (may equal title).
        posted_by:       Email of the posting teacher/SM.
        posted_by_name:  Display name of the poster.
        points:          Points awarded to the winner (default 20).
        expires_hours:   Hours until the challenge closes (default 48).
        class_id:        ID of the class this challenge belongs to.
    Returns:
        ID of the created challenge row (UUID string).
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires = (now + timedelta(hours=expires_hours)).isoformat(timespec='seconds')
    now_ts = now.isoformat(timespec='seconds')
    execute(
        f"INSERT INTO {p}_challenges "
        f"(id, title, description, posted_by, posted_by_name, class_id, points, expires_at, created_at) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ch_id, title, description, posted_by, posted_by_name, class_id, points, expires, now_ts),
        db=db
    )
    return ch_id


def accept_challenge(tenant: dict, challenge_id: str, student_email: str,
                     student_name: str, duration_seconds: int = 30) -> bool:
    """Accept a challenge on behalf of a student. Sets a response_due window.

    Args:
        tenant:           Vessel tenant dict.
        challenge_id:     ID of the target challenge.
        student_email:    Accepting student's email.
        student_name:     Accepting student's display name.
        duration_seconds: Response window in seconds (default 30).
    Returns:
        True if accepted; False if already accepted or challenge is resolved.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    ch = fetch_one(
        f"SELECT id, is_resolved FROM {p}_challenges WHERE id = ?",
        (challenge_id,), db=db
    )
    if not ch or ch['is_resolved']:
        return False

    existing = fetch_one(
        f"SELECT id FROM {p}_challenge_acceptances "
        f"WHERE challenge_id = ? AND student_email = ?",
        (challenge_id, student_email), db=db
    )
    if existing:
        return False

    now = datetime.now(timezone.utc)
    response_due = (now + timedelta(seconds=duration_seconds)).isoformat(timespec='seconds')
    acc_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_challenge_acceptances "
        f"(id, challenge_id, student_email, student_name, response_due) "
        f"VALUES (?, ?, ?, ?, ?)",
        (acc_id, challenge_id, student_email, student_name, response_due),
        db=db
    )
    return True


def submit_challenge_response(tenant: dict, challenge_id: str,
                              student_email: str, student_name: str,
                              response_text: str) -> bool:
    """Submit a response within the 30-second acceptance window.

    Args:
        tenant:        Vessel tenant dict.
        challenge_id:  ID of the accepted challenge.
        student_email: Submitting student's email.
        student_name:  Submitting student's display name.
        response_text: Text or URL of the response.
    Returns:
        False if the student hasn't accepted, the window expired, or they
        already responded. True on successful insert.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    acc = fetch_one(
        f"SELECT * FROM {p}_challenge_acceptances "
        f"WHERE challenge_id = ? AND student_email = ?",
        (challenge_id, student_email), db=db
    )
    if not acc or acc['responded']:
        return False

    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if now > acc['response_due']:
        return False  # window expired

    resp_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_challenge_responses "
        f"(id, challenge_id, student_email, student_name, response_text) "
        f"VALUES (?, ?, ?, ?, ?)",
        (resp_id, challenge_id, student_email, student_name, response_text),
        db=db
    )
    execute(
        f"UPDATE {p}_challenge_acceptances SET responded = 1 WHERE id = ?",
        (acc['id'],), db=db
    )
    return True


def get_challenge_responses(tenant: dict, challenge_id: str) -> list[dict]:
    """Return all responses for a challenge, enriched with rating counts.

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the target challenge.
    Returns:
        List of response dicts with ``favorite_count`` and ``rating_count`` keys.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    responses = fetch_all(
        f"SELECT * FROM {p}_challenge_responses WHERE challenge_id = ? ORDER BY created_at",
        (challenge_id,), db=db
    )
    result = []
    for r in responses:
        d = dict(r)
        fav_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings "
            f"WHERE response_id = ? AND is_favorite = 1",
            (r['id'],), db=db
        )
        d['favorite_count'] = fav_row['cnt'] if fav_row else 0
        rat_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings WHERE response_id = ?",
            (r['id'],), db=db
        )
        d['rating_count'] = rat_row['cnt'] if rat_row else 0
        result.append(d)
    return result


def rate_challenge_response(tenant: dict, challenge_id: str,
                            rater_email: str, response_id: str,
                            is_favorite: bool = True) -> bool:
    """Rate (favorite) a response. One rating per person per challenge (UNIQUE constraint).

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the challenge being rated.
        rater_email:  Email of the rating student.
        response_id:  ID of the specific response being rated.
        is_favorite:  True to mark as favorite (default True).
    Returns:
        True on success; False if an error occurs.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    try:
        rat_id = str(uuid.uuid4())
        execute(
            f"INSERT OR REPLACE INTO {p}_challenge_ratings "
            f"(id, challenge_id, response_id, rater_email, is_favorite) "
            f"VALUES (?, ?, ?, ?, ?)",
            (rat_id, challenge_id, response_id, rater_email, 1 if is_favorite else 0),
            db=db
        )
        return True
    except Exception:
        return False


def resolve_challenge_winner(tenant: dict, challenge_id: str) -> dict | None:
    """Resolve an expired challenge by selecting the most-voted response.

    Tied leaders are broken randomly. Awards the challenge's ``points`` to the
    winner's client record, marks the challenge is_resolved=1, is_active=0.

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the challenge to resolve.
    Returns:
        Dict with challenge_id, winner_email, winner_name, points_awarded, and
        response keys; or None if not expired, already resolved, or no responses.
    """
    import random as _random
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    ch = fetch_one(
        f"SELECT * FROM {p}_challenges WHERE id = ? AND is_resolved = 0",
        (challenge_id,), db=db
    )
    if not ch:
        return None

    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if now < ch['expires_at']:
        return None  # challenge still running

    responses = get_challenge_responses(tenant, challenge_id)
    if not responses:
        execute(
            f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?",
            (challenge_id,), db=db
        )
        return None

    max_votes = max(r['favorite_count'] for r in responses)
    tied = [r for r in responses if r['favorite_count'] == max_votes]
    winner_resp = _random.choice(tied)

    winner_email = winner_resp['student_email']
    winner_name  = winner_resp['student_name']
    points       = ch.get('points') or 20

    execute(
        f"UPDATE {p}_clients SET points = COALESCE(points, 0) + ? WHERE email = ?",
        (points, winner_email), db=db
    )
    execute(
        f"UPDATE {p}_challenges "
        f"SET is_resolved = 1, is_active = 0, winner_email = ?, winner_name = ? "
        f"WHERE id = ?",
        (winner_email, winner_name, challenge_id), db=db
    )
    return {
        'challenge_id':   challenge_id,
        'winner_email':   winner_email,
        'winner_name':    winner_name,
        'points_awarded': points,
        'response':       winner_resp,
    }


def close_challenge(tenant: dict, challenge_id: str) -> bool:
    """Manually close an active challenge (teacher action). No winner awarded.

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the challenge to close.
    Returns:
        True if found and closed; False if not found or already resolved.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch = fetch_one(
        f"SELECT id FROM {p}_challenges WHERE id = ? AND is_resolved = 0",
        (challenge_id,), db=db
    )
    if not ch:
        return False
    execute(
        f"UPDATE {p}_challenges SET is_resolved = 1, is_active = 0 WHERE id = ?",
        (challenge_id,), db=db
    )
    return True


def delete_challenge(tenant: dict, challenge_id: str) -> bool:
    """Hard-delete a challenge and all associated acceptances, responses, and ratings.

    Args:
        tenant:       Vessel tenant dict.
        challenge_id: ID of the challenge to delete.
    Returns:
        True if found and deleted; False if not found.
    """
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    ch = fetch_one(f"SELECT id FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    if not ch:
        return False
    execute(f"DELETE FROM {p}_challenge_ratings WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenge_responses WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenge_acceptances WHERE challenge_id = ?", (challenge_id,), db=db)
    execute(f"DELETE FROM {p}_challenges WHERE id = ?", (challenge_id,), db=db)
    return True
