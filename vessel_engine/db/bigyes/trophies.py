# ── BigYes — Trophies & Messaging Domain ─────────────────────────────────────
"""Trophy/achievement system and BigYes-specific messaging helpers.

Covers: trophy definitions, schema bootstrap, per-student condition evaluation
and award granting, student/admin trophy queries, and the BigYes messaging
helpers that surface classmate/teacher contact lists.
"""
import uuid

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p, _table_exists
from vessel_engine.db.schedule import _ensure_terms_schema
from vessel_engine.db.comms import send_inbox_message
from vessel_engine.staff_roles import is_admin_type
from vessel_engine.db.bigyes.challenges import _ensure_challenge_schema


# ── Trophy Definitions ────────────────────────────────────────────────────────

TROPHY_DEFINITIONS = [
    # condition keys: points_threshold, challenges_won, responses_given,
    #                 attendance_count, volunteer_count, first_challenge,
    #                 challenges_accepted, perfect_attendance, challenges_rated,
    #                 min_favorites, speed_response
    {
        'slug': 'first_scene',
        'name': 'First Scene',
        'description': 'Accept your very first challenge',
        'icon': '🎬',
        'condition': {'first_challenge': True},
    },
    {
        'slug': 'first_yes',
        'name': 'First "Yes, And…"',
        'description': 'Submit your first challenge response',
        'icon': '🎭',
        'condition': {'responses_given': 1},
    },
    {
        'slug': 'challenge_5',
        'name': 'Scene Veteran',
        'description': 'Accept 5 challenges',
        'icon': '🎪',
        'condition': {'challenges_accepted': 5},
    },
    {
        'slug': 'challenge_10',
        'name': 'Stage Regular',
        'description': 'Accept 10 challenges',
        'icon': '🎯',
        'condition': {'challenges_accepted': 10},
    },
    {
        'slug': 'challenge_15',
        'name': 'Daredevil',
        'description': 'Accept 15 challenges',
        'icon': '🔥',
        'condition': {'challenges_accepted': 15},
    },
    {
        'slug': 'challenge_20',
        'name': 'Unstoppable',
        'description': 'Accept 20 challenges',
        'icon': '🌪️',
        'condition': {'challenges_accepted': 20},
    },
    {
        'slug': 'winner_1',
        'name': 'Crowd Pleaser',
        'description': 'Win your first challenge',
        'icon': '👏',
        'condition': {'challenges_won': 1},
    },
    {
        'slug': 'winner_5',
        'name': 'Five-Time Champion',
        'description': 'Win 5 challenges',
        'icon': '🥇',
        'condition': {'challenges_won': 5},
    },
    {
        'slug': 'winner_10',
        'name': 'Decathlon Victor',
        'description': 'Win 10 challenges',
        'icon': '🏆',
        'condition': {'challenges_won': 10},
    },
    {
        'slug': 'winner_15',
        'name': 'Fifteen-Laurel Star',
        'description': 'Win 15 challenges',
        'icon': '🌟',
        'condition': {'challenges_won': 15},
    },
    {
        'slug': 'winner_20',
        'name': 'Grand Champion',
        'description': 'Win 20 challenges',
        'icon': '👑',
        'condition': {'challenges_won': 20},
    },
    {
        'slug': 'rising_star',
        'name': 'Rising Star',
        'description': 'Earn 50 points total',
        'icon': '⭐',
        'condition': {'points_threshold': 50},
    },
    {
        'slug': 'improv_adept',
        'name': 'Improv Adept',
        'description': 'Earn 150 points total',
        'icon': '🌟',
        'condition': {'points_threshold': 150},
    },
    {
        'slug': 'improv_master',
        'name': 'Improv Master',
        'description': 'Earn 300 points total',
        'icon': '👑',
        'condition': {'points_threshold': 300},
    },
    {
        'slug': 'crowd_favorite',
        'name': 'Crowd Favorite',
        'description': 'Get 10 favorites on your responses',
        'icon': '💫',
        'condition': {'responses_given': 10, 'min_favorites': 10},
    },
    {
        'slug': 'social_butterfly',
        'name': 'Social Butterfly',
        'description': 'Rate 5 different challenges',
        'icon': '🦋',
        'condition': {'challenges_rated': 5},
    },
    {
        'slug': 'iron_will',
        'name': 'Iron Will',
        'description': 'Respond within 10 seconds of accepting',
        'icon': '⚡',
        'condition': {'speed_response': True},
    },
    {
        'slug': 'perfect_attendance',
        'name': 'Perfect Attendance',
        'description': 'Attend every class in a term without missing a single session',
        'icon': '📋',
        'condition': {'perfect_attendance': True},
    },
]


# ── Schema Bootstrap ──────────────────────────────────────────────────────────

def _ensure_trophy_schema(tenant: dict) -> None:
    """Create the trophies table if it doesn't exist yet.

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_trophies (
            id           TEXT PRIMARY KEY,
            client_email TEXT NOT NULL,
            slug         TEXT NOT NULL,
            name         TEXT NOT NULL,
            description  TEXT NOT NULL DEFAULT '',
            icon         TEXT NOT NULL DEFAULT '🏆',
            awarded_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(client_email, slug)
        )
    """)
    db.commit()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _check_perfect_attendance(tenant: dict, client_email: str) -> bool:
    """Return True if the student attended every enrolled class in the current term.

    Args:
        tenant:       Vessel tenant dict.
        client_email: Email of the student to evaluate.
    Returns:
        True if attended_classes >= enrolled_classes for the current active term.
    """
    from datetime import date as _date
    _ensure_terms_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    today = _date.today().isoformat()
    current_term = fetch_one(
        f"SELECT * FROM {p}_terms "
        f"WHERE start_date <= ? AND end_date >= ? ORDER BY start_date DESC LIMIT 1",
        (today, today), db=db
    )
    if not current_term:
        return False

    enrolled_sessions = fetch_one(
        f"SELECT COUNT(DISTINCT c.id) AS cnt "
        f"FROM {p}_enrollments e "
        f"JOIN {p}_classes c ON c.id = e.class_id AND c.is_active = 1 "
        f"JOIN {p}_clients cl ON cl.id = e.client_id AND cl.email = ? "
        f"WHERE c.term_id = ? OR (c.term_id IS NULL AND c.schedule_day != '')",
        (client_email, current_term['id']), db=db
    )
    if not enrolled_sessions or enrolled_sessions['cnt'] == 0:
        return False

    attended = fetch_one(
        f"SELECT COUNT(DISTINCT a.class_id) AS cnt "
        f"FROM {p}_attendance a "
        f"JOIN {p}_clients c ON c.id = a.client_id AND c.email = ? "
        f"JOIN {p}_classes cl ON cl.id = a.class_id",
        (client_email,), db=db
    )
    return (attended['cnt'] if attended else 0) >= enrolled_sessions['cnt']


# ── Award Logic ───────────────────────────────────────────────────────────────

def _check_and_award_trophies(tenant: dict, client_email: str) -> list[dict]:
    """Evaluate all trophy conditions and insert any newly earned trophies.

    Idempotent: ``INSERT OR IGNORE`` prevents duplicate awards for the same
    (client_email, slug) pair. Returns only *newly* awarded trophies.

    Args:
        tenant:       Vessel tenant dict.
        client_email: Email of the student to evaluate.
    Returns:
        List of newly awarded trophy dicts (empty if none new).
    """
    # pylint: disable=too-many-locals
    # Phase 18: a vessel with the trophy_scheme module (ImprovazApp) uses its own points-bearing
    # catalog instead of this loop. None = scheme off for this vessel, carry on as before.
    from vessel_engine.modules.trophy_scheme.hook import award_if_enabled
    delegated = award_if_enabled(tenant, client_email)
    if delegated is not None:
        return delegated

    _ensure_trophy_schema(tenant)
    _ensure_challenge_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    student = fetch_one(f"SELECT * FROM {p}_clients WHERE email = ?", (client_email,), db=db)
    if not student:
        return []

    points = student.get('points') or 0

    existing_slugs = {
        r['slug'] for r in fetch_all(
            f"SELECT slug FROM {p}_trophies WHERE client_email = ?",
            (client_email,), db=db
        )
    }

    try:  # co-winners of a tie live in the winners table; older wins only have winner_email
        from vessel_engine.modules.challenges.voting import ensure_winners_table
        ensure_winners_table(tenant)
        ch_won_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenges c WHERE c.is_resolved = 1 AND (c.winner_email = ? "
            f"OR c.id IN (SELECT challenge_id FROM {p}_challenge_winners WHERE email = ?))",
            (client_email, client_email), db=db
        )
    except Exception:
        ch_won_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenges WHERE winner_email = ? AND is_resolved = 1",
            (client_email,), db=db
        )
    challenges_won = ch_won_row['cnt'] if ch_won_row else 0

    resp_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_responses WHERE student_email = ?",
        (client_email,), db=db
    )
    responses_given = resp_row['cnt'] if resp_row else 0

    fav_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_ratings cr "
        f"JOIN {p}_challenge_responses r ON r.id = cr.response_id "
        f"WHERE r.student_email = ? AND cr.is_favorite = 1",
        (client_email,), db=db
    )
    total_favorites = fav_row['cnt'] if fav_row else 0

    rated_row = fetch_one(
        f"SELECT COUNT(DISTINCT challenge_id) AS cnt FROM {p}_challenge_ratings "
        f"WHERE rater_email = ?",
        (client_email,), db=db
    )
    challenges_rated = rated_row['cnt'] if rated_row else 0

    acc_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances WHERE student_email = ?",
        (client_email,), db=db
    )
    challenges_accepted = acc_row['cnt'] if acc_row else 0

    att_row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_attendance a "
        f"JOIN {p}_clients c ON c.id = a.client_id WHERE c.email = ?",
        (client_email,), db=db
    )
    attendance_count = att_row['cnt'] if att_row else 0

    # Speed-response count — tolerates barebones tables missing student_email
    try:
        speed_row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_challenge_acceptances ac "
            f"JOIN {p}_challenge_responses r ON r.challenge_id = ac.challenge_id "
            f"   AND r.student_email = ac.student_email "
            f"WHERE ac.student_email = ? "
            f"   AND (julianday(r.created_at) - julianday(ac.accepted_at)) * 86400 <= 10",
            (client_email,), db=db
        )
        speed_count = speed_row['cnt'] if speed_row else 0
    except Exception:
        speed_count = 0

    newly_awarded: list[dict] = []

    for trophy in TROPHY_DEFINITIONS:
        if trophy['slug'] in existing_slugs:
            continue

        cond = trophy['condition']
        earned = False

        if 'points_threshold' in cond and points >= cond['points_threshold']:
            earned = True
        elif 'first_challenge' in cond and challenges_accepted >= 1:
            earned = True
        elif 'responses_given' in cond and 'min_favorites' in cond:
            if responses_given >= cond['responses_given'] and total_favorites >= cond['min_favorites']:
                earned = True
        elif 'responses_given' in cond and responses_given >= cond.get('responses_given', 1):
            earned = True
        elif 'challenges_won' in cond and challenges_won >= cond['challenges_won']:
            earned = True
        elif 'challenges_accepted' in cond and challenges_accepted >= cond['challenges_accepted']:
            earned = True
        elif 'challenges_rated' in cond and challenges_rated >= cond['challenges_rated']:
            earned = True
        elif 'speed_response' in cond and speed_count >= 1:
            earned = True
        elif 'attendance_count' in cond and attendance_count >= cond['attendance_count']:
            earned = True
        elif 'perfect_attendance' in cond:
            earned = _check_perfect_attendance(tenant, client_email)

        if earned:
            trophy_id = str(uuid.uuid4())
            execute(
                f"INSERT OR IGNORE INTO {p}_trophies "
                f"(id, client_email, slug, name, description, icon) "
                f"VALUES (?, ?, ?, ?, ?, ?)",
                (trophy_id, client_email, trophy['slug'], trophy['name'],
                 trophy['description'], trophy['icon']),
                db=db
            )
            newly_awarded.append({
                'id':          trophy_id,
                'slug':        trophy['slug'],
                'name':        trophy['name'],
                'description': trophy['description'],
                'icon':        trophy['icon'],
            })

    return newly_awarded


# ── Trophy Queries ────────────────────────────────────────────────────────────

def get_student_trophies(tenant: dict, client_email: str) -> list[dict]:
    """Return all trophies earned by a student, newest first.

    Args:
        tenant:       Vessel tenant dict.
        client_email: Email of the student.
    Returns:
        List of trophy row dicts.
    """
    _ensure_trophy_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_trophies WHERE client_email = ? ORDER BY awarded_at DESC",
        (client_email,), db=db
    )


def get_all_trophies(tenant: dict) -> list[dict]:
    """Return all trophy definitions enriched with the earned count per trophy.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of trophy definition dicts, each with an ``earned_count`` key.
    """
    _ensure_trophy_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    result = []
    for trophy in TROPHY_DEFINITIONS:
        row = fetch_one(
            f"SELECT COUNT(*) AS cnt FROM {p}_trophies WHERE slug = ?",
            (trophy['slug'],), db=db
        )
        result.append({**trophy, 'earned_count': row['cnt'] if row else 0})
    return result


# ── BigYes Messaging Helpers ──────────────────────────────────────────────────

def send_student_message(tenant: dict, sender_email: str, sender_name: str,
                         recipient_email: str, subject: str, body: str) -> str:
    """Send a message from one student/teacher to another via the inbox.

    Thin wrapper over :func:`vessel_engine.db.comms.send_inbox_message`.

    Args:
        tenant:          Vessel tenant dict.
        sender_email:    Sender's email address.
        sender_name:     Sender's display name.
        recipient_email: Recipient's email address.
        subject:         Message subject line.
        body:            Message body text.
    Returns:
        UUID of the created inbox row.
    """
    return send_inbox_message(tenant, sender_email, sender_name,
                              recipient_email, subject, body)


def get_sent_messages(tenant: dict, sender_email: str) -> list[dict]:
    """Return messages sent by a specific email address, newest first.

    Args:
        tenant:       Vessel tenant dict.
        sender_email: Email of the sender.
    Returns:
        List of inbox row dicts where sender_email matches.
    """
    from vessel_engine.db.comms import _ensure_inbox_schema
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    return fetch_all(
        f"SELECT * FROM {p}_inbox WHERE sender_email = ? ORDER BY created_at DESC",
        (sender_email,), db=db
    )


def get_students_for_messaging(tenant: dict, current_email: str,
                                hidden_emails: set | None = None,
                                classmates_only: bool = True) -> dict:
    """Return categorized recipients the current user may message.

    For student callers (``classmates_only=True``) the ``students`` bucket is
    restricted to people sharing at least one enrolled class. Teachers and
    stage managers are always included.

    Args:
        tenant:          Vessel tenant dict.
        current_email:   Requesting user's email (excluded from results).
        hidden_emails:   Set of emails to suppress (e.g. owner ghost accounts).
        classmates_only: True restricts students to classmates; False returns all.
    Returns:
        Dict with ``teachers`` and ``students`` lists, each containing
        ``{email, name, identity}`` dicts.
    """
    p, db = _p(tenant), _db(tenant)
    _hidden = hidden_emails or set()

    caller_row = None
    if classmates_only and _table_exists(db, f'{p}_enrollments'):
        caller_row = db.execute(
            f"SELECT id FROM {p}_clients WHERE email = ? AND is_active = 1 LIMIT 1",
            (current_email,),
        ).fetchone()

    classmate_ids: set | None = None
    if caller_row and classmates_only:
        classmate_rows = db.execute(
            f"SELECT DISTINCT e2.client_id "
            f"FROM {p}_enrollments e1 "
            f"JOIN {p}_enrollments e2 ON e2.class_id = e1.class_id "
            f"WHERE e1.client_id = ? AND e2.client_id != e1.client_id",
            (caller_row['id'],),
        ).fetchall()
        classmate_ids = {r[0] for r in classmate_rows}

    rows = fetch_all(
        f"SELECT id, email, full_name, identity FROM {p}_clients "
        f"WHERE email IS NOT NULL AND email != '' AND email != ? AND is_active = 1 "
        f"ORDER BY full_name",
        (current_email,), db=db
    )

    teachers, students = [], []
    for r in rows:
        if r['email'] in _hidden:
            continue
        person = {'email': r['email'], 'name': r['full_name'], 'identity': r['identity']}
        if r['identity'] == 'teacher' or is_admin_type(r['identity']):
            teachers.append(person)
        else:
            if classmate_ids is not None and r['id'] not in classmate_ids:
                continue
            students.append(person)

    return {'teachers': teachers, 'students': students}
