"""
seed_improvazilla.py — Seed LOCAL test data for the Improvazilla vessel.

Fills every section that is live for Improvazilla: accounts (platform + vessel),
classes, enrollments, class sessions, attendance, session/student notes,
self-evaluations, challenges (+responses, ratings), trophies, inbox, member
payments and the Wealth Tapestry. Shows, volunteer shifts and reports are
deliberately skipped (module off / dropped / deferred for this vessel).

Run from the kotodama project root, in your own terminal:
  source venv/bin/activate
  python scripts/seed_improvazilla.py --dry-run     # run everything, then roll back
  python scripts/seed_improvazilla.py               # backup, then seed

Safety:
  * LOCAL ONLY — refuses to run when RENDER / FLASK_ENV=production is set.
  * Takes a timestamped backup of both databases before writing anything.
  * Additive and idempotent: fixed IDs + INSERT OR IGNORE. No DELETE and no
    UPDATE statements exist in this script. Re-running is a no-op.
"""
import argparse
import json
import os
import sqlite3
import sys
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import bcrypt
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')

TENANT_SLUG = 'improvazilla'
PREFIX = 'improvazilla'
VESSEL_DB = ROOT / 'instances' / 'improvazilla' / 'improvazilla.db'
PLATFORM_DB = Path(os.environ.get('PLATFORM_DB_PATH', 'kotodama.db'))
if not PLATFORM_DB.is_absolute():
    PLATFORM_DB = ROOT / PLATFORM_DB
BACKUP_ROOT = ROOT / 'backups'

SEED_NS = uuid.UUID('6f0c7a52-5b1e-4c0e-9a57-1a2b3c4d5e6f')
TEST_PASSWORD = 'kaiju-test-2026'
EMAIL_DOMAIN = 'improvazilla.local'
AUTUMN_TERM_ID = 'improvazilla_term_autumn'
PAST_WEEKS = 3
MONTHLY_FEE = 14000
DEFAULT_ROOM = 'Studio A'
BCRYPT_ROUNDS = 12
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

USERS = [
    dict(key='haruka', name='Haruka Mori', identity='stage_manager', role_type='Stage_Manager',
         finances=1, paid=True, bio='Stage Manager and lead teacher at Tokyo Comedy Store.'),
    dict(key='daniel', name='Daniel Okafor', identity='teacher', role_type='Company_Player',
         finances=0, paid=True, bio='Teacher. Scene work and long-form.'),
    dict(key='kenji', name='Kenji Watanabe', identity='student', role_type='Company_Player',
         finances=0, paid=True, points=50, bio='Third term. Loves heightened scenes.'),
    dict(key='mei', name='Mei Sato', identity='student', role_type='Patron',
         finances=0, paid=True, points=15, bio='Here to get braver on stage.'),
    dict(key='priya', name='Priya Nair', identity='student', role_type='Patron',
         finances=0, paid=False, bio='New this term.'),
    dict(key='tomas', name='Tomás Herrera', identity='student', role_type='Patron',
         finances=0, paid=True, bio='Visiting from Barcelona for the autumn.'),
]

CLASSES = [
    dict(key='foundations', name='Improv Foundations', teacher='haruka', day='Monday',
         time='19:00', fee='¥14,000', capacity=12, color='#BE2A1E',
         roster=['kenji', 'mei', 'priya', 'tomas']),
    dict(key='scenework', name='Scene Work Lab', teacher='daniel', day='Wednesday',
         time='19:30', fee='¥16,000', capacity=10, color='#E8A724',
         roster=['kenji', 'priya']),
    dict(key='longform', name='Long Form Lab', teacher='haruka', day='Friday',
         time='19:00', fee='¥18,000', capacity=8, color='#1F6F6B',
         roster=['kenji', 'mei', 'tomas']),
    dict(key='openjam', name='Sunday Open Jam', teacher='daniel', day='Sunday',
         time='15:00', fee='¥1,500', capacity=20, color='#7A4A8C',
         roster=['kenji', 'mei', 'priya', 'tomas']),
]

# (class_key, session_index) -> (status, substitute_teacher_key, room)
# Session status is only 'scheduled' | 'cancelled' (class_tracker MODULE.md).
SESSION_EXCEPTIONS = {
    ('scenework', 1): ('cancelled', None, None),
    ('foundations', 1): ('scheduled', 'daniel', 'Studio B'),
}

WENT_WELL = ['Everyone said yes to the first offer.', 'Strong listening in the pair scenes.',
             'The group found the game of the scene quickly.']
WENT_WRONG = ['Warm-up ran long, rushed the debrief.', 'Two scenes stalled on questions.',
              'Side-coaching came too late.']
ACTIVITIES = ['Zip Zap Zop, Yes-And chains, two-line scenes', 'Emotional range ladder, platform drills',
              'Harold opening, group game, debrief circle']
STUDENT_NOTES = ['Took a real risk in the closing scene.',
                 'Great support of partners; push for bolder first lines.',
                 'Quiet today — check in next week.', 'Breakthrough with object work.']
PROUD = ['My first big laugh from the group.', 'I stopped planning and just listened.']
NEXT = ['Make stronger physical choices.', 'Start scenes with an emotion.']
NOTE_TO_TEACHER = ['Thanks for the patient feedback!', 'Can we do more group-game work?']

CHALLENGES = [
    dict(key='furniture', title='Talking Furniture', class_key='foundations', points=20,
         created_days=-2, expires_days=3, resolved=False, winner=None, favourite='kenji',
         description='Your character discovers they can talk to furniture. First thing they say?',
         responses={'kenji': 'Oh good, a chair. Finally someone who sits and listens.',
                    'mei': 'Sofa, I need to tell you about my landlord...',
                    'tomas': 'Table, you have been holding up my life for years.'}),
    dict(key='press', title='Kaiju Press Conference', class_key='longform', points=30,
         created_days=-9, expires_days=-5, resolved=True, winner='kenji', favourite='kenji',
         description='You are the mayor explaining why the kaiju is now a city employee.',
         responses={'kenji': 'Citizens, he has a pension plan and a parking space.',
                    'mei': 'We asked him nicely. He asked for dental.',
                    'priya': 'Please direct all stomping complaints to HR.'}),
    dict(key='monster', title='Stage-Fright Monster', class_key='openjam', points=20,
         created_days=0, expires_days=6, resolved=False, winner=None, favourite=None,
         description='Introduce your stage fright as a houseguest. Keep it polite.', responses={}),
]

TROPHIES = [('kenji', 'first_scene', 'First Scene', '🎬'), ('kenji', 'winner_1', 'Crowd Pleaser', '👏'),
            ('mei', 'first_yes', 'First "Yes, And…"', '🎭')]

LEDGER_EXPENSES = [
    dict(key='rent', category='overhead', amount=120000, desc='Studio rent — Shimokitazawa',
         recurring=True, interval='monthly', exp_category='rent'),
    dict(key='software', category='overhead', amount=3000, desc='Kotodama hosting',
         recurring=True, interval='monthly', exp_category='software'),
    dict(key='props', category='inventory', amount=8500, desc='Foam props and chairs',
         recurring=False, interval=None, exp_category='other'),
]


def _sid(key):
    return str(uuid.uuid5(SEED_NS, key))


def _email(key):
    return f'{key}@{EMAIL_DOMAIN}'


def _name(key):
    return next(u['name'] for u in USERS if u['key'] == key)


def _stamp(day, time_str='12:00'):
    return f'{day.isoformat()}T{time_str}:00'


def _put(vdb, counts, table, row):
    """INSERT OR IGNORE into a vessel table; table is a code constant, values are bound."""
    cols = ', '.join(row)
    marks = ', '.join('?' for _ in row)
    cur = vdb.execute(f'INSERT OR IGNORE INTO {PREFIX}_{table} ({cols}) VALUES ({marks})',
                      tuple(row.values()))
    counts[table] += cur.rowcount


def refuse_in_production():
    if os.environ.get('RENDER') or os.environ.get('FLASK_ENV') == 'production':
        sys.exit('Refusing to seed: this is a LOCAL-ONLY script (production env detected).')


def backup_databases():
    """Copy both DBs with the sqlite backup API into backups/seed_improvazilla_<ts>/."""
    target = BACKUP_ROOT / f'seed_improvazilla_{datetime.now():%Y%m%d_%H%M%S_%f}'
    target.mkdir(parents=True, exist_ok=False)
    for src_path in (PLATFORM_DB, VESSEL_DB):
        src = sqlite3.connect(f'file:{src_path}?mode=ro', uri=True)
        dst = sqlite3.connect(target / src_path.name)
        src.backup(dst)
        dst.close()
        src.close()
    print(f'Backup written to {target}')


def seed_accounts(pdb, vdb, counts, force_change):
    """Create platform persons/identities and vessel clients; return {key: client_id}."""
    pw_hash = None
    ids = {}
    now = datetime.utcnow().isoformat()
    for u in USERS:
        email = _email(u['key'])
        person = pdb.execute('SELECT id FROM persons WHERE email = ?', (email,)).fetchone()
        if person is None:
            pw_hash = pw_hash or bcrypt.hashpw(
                TEST_PASSWORD.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()
            person_id = _sid('person:' + u['key'])
            pdb.execute(
                'INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) '
                "VALUES (?, ?, ?, ?, 'tenant_user', 1, ?)", (person_id, email, pw_hash, u['name'], now))
            pdb.execute(
                'INSERT INTO identities (id, person_id, tenant_slug, identity_type, can_view_finances, '
                'is_owner, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)',
                (_sid('identity:' + u['key']), person_id, TENANT_SLUG, u['identity'], u['finances'], now))
            counts['persons'] += 1
        ids[u['key']] = _ensure_client(vdb, counts, u, email, force_change)
    return ids


def _ensure_client(vdb, counts, u, email, force_change):
    found = vdb.execute(f'SELECT id FROM {PREFIX}_clients WHERE email = ?', (email,)).fetchone()
    if found:
        return found[0]
    is_student = u['identity'] == 'student'
    client_id = _sid('client:' + u['key'])
    _put(vdb, counts, 'clients', dict(
        id=client_id, full_name=u['name'], email=email, identity=u['identity'],
        role_type=u['role_type'], bio=u['bio'], can_view_finances=u['finances'],
        must_change_password=int(force_change), is_active=1,
        monthly_fee=MONTHLY_FEE if is_student else 0,
        payment_status='paid' if u['paid'] else 'pending', points=u.get('points', 0)))
    return client_id


def _session_dates(day_name, today):
    last = today - timedelta(days=(today.weekday() - WEEKDAYS.index(day_name)) % 7)
    return [last - timedelta(weeks=k) for k in range(PAST_WEEKS, -1, -1)] + [last + timedelta(weeks=1)]


def seed_classes_and_sessions(vdb, counts, ids, today):
    """Classes, enrollments, sessions. Returns the session records for downstream seeders."""
    sessions = []
    for c in CLASSES:
        class_id = _sid('class:' + c['key'])
        _put(vdb, counts, 'classes', dict(
            id=class_id, name=c['name'], instructor=_name(c['teacher']), trainer_id=ids[c['teacher']],
            schedule_day=c['day'], schedule_time=c['time'], fee=c['fee'], capacity=c['capacity'],
            class_color=c['color'], is_active=1, term_id=AUTUMN_TERM_ID))
        for s in c['roster']:
            _put(vdb, counts, 'enrollments', dict(
                id=_sid(f'enroll:{c["key"]}:{s}'), client_id=ids[s], class_id=class_id))
        sessions += _seed_sessions(vdb, counts, c, class_id, ids, today)
    return sessions


def _seed_sessions(vdb, counts, c, class_id, ids, today):
    out = []
    for idx, day in enumerate(_session_dates(c['day'], today)):
        status, sub, room = SESSION_EXCEPTIONS.get((c['key'], idx), ('scheduled', None, None))
        sid = _sid(f'session:{c["key"]}:{day}')
        _put(vdb, counts, 'class_sessions', dict(
            id=sid, class_id=class_id, session_date=day.isoformat(), status=status,
            substitute_teacher_id=ids[sub] if sub else None, room=room or DEFAULT_ROOM))
        out.append(dict(id=sid, cls=c, idx=idx, day=day, status=status, teacher=sub or c['teacher'],
                        past=day < today, class_id=class_id))
    return out


def seed_attendance(vdb, counts, ids, sessions):
    for s in (x for x in sessions if x['past'] and x['status'] != 'cancelled'):
        for student in s['cls']['roster']:
            weight = sum(map(ord, student)) + s['idx']
            # The Class Reports counters read attendance.notes as exactly
            # present | late | absent (anything else counts as nothing).
            status = 'absent' if weight % 5 == 0 else ('late' if weight % 7 == 0 else 'present')
            _put(vdb, counts, 'attendance', dict(
                id=_sid(f'att:{s["cls"]["key"]}:{s["day"]}:{student}'), client_id=ids[student],
                class_id=s['class_id'], notes=status,
                checked_in_at=_stamp(s['day'], s['cls']['time'])))


def seed_class_tracker(vdb, counts, ids, sessions):
    """Session notes, student notes, self-evaluations for past, held sessions."""
    held = [s for s in sessions if s['past'] and s['status'] != 'cancelled']
    for n, s in enumerate(held):
        teacher = s['teacher']
        _put(vdb, counts, 'session_notes', dict(
            id=_sid(f'snote:{s["id"]}'), session_id=s['id'], teacher_id=ids[teacher],
            teacher_name=_name(teacher), went_well=WENT_WELL[n % 3], went_wrong=WENT_WRONG[n % 3],
            activities=ACTIVITIES[n % 3], visibility='shared' if n % 2 == 0 else 'private',
            created_at=_stamp(s['day'], '21:30')))
        for k, student in enumerate(s['cls']['roster'][:2]):
            _put(vdb, counts, 'student_notes', dict(
                id=_sid(f'stnote:{s["id"]}:{student}'), session_id=s['id'], student_id=ids[student],
                teacher_id=ids[teacher], teacher_name=_name(teacher),
                note_text=STUDENT_NOTES[(n + k) % 4], visibility='shared' if k == 0 else 'private',
                created_at=_stamp(s['day'], '21:40')))
    _seed_self_evals(vdb, counts, ids, held)


def _seed_self_evals(vdb, counts, ids, held):
    latest = {}
    for s in held:
        latest[s['cls']['key']] = s
    for s in latest.values():
        for k, student in enumerate(s['cls']['roster']):
            answers = dict(confidence=3 + k % 3, risk_taking=3 + (k + 1) % 3, listening=4 + k % 2,
                           felt_supported=5 - k % 2, proud_moment=PROUD[k % 2],
                           work_on_next=NEXT[k % 2], note_to_teacher=NOTE_TO_TEACHER[k % 2])
            _put(vdb, counts, 'self_eval_responses', dict(
                id=_sid(f'eval:{s["id"]}:{student}'), session_id=s['id'], student_id=ids[student],
                answers=json.dumps(answers), created_at=_stamp(s['day'], '22:00')))


def seed_challenges(vdb, counts, today):
    teacher = 'haruka'
    for ch in CHALLENGES:
        cid = _sid('challenge:' + ch['key'])
        winner = ch['winner']
        _put(vdb, counts, 'challenges', dict(
            id=cid, title=ch['title'], description=ch['description'], posted_by=_email(teacher),
            posted_by_name=_name(teacher), class_id=_sid('class:' + ch['class_key']),
            points=ch['points'], created_at=_stamp(today + timedelta(days=ch['created_days'])),
            expires_at=_stamp(today + timedelta(days=ch['expires_days'])),
            is_resolved=int(ch['resolved']), is_active=1,
            winner_email=_email(winner) if winner else None,
            winner_name=_name(winner) if winner else None))
        for student, text in ch['responses'].items():
            rid = _sid(f'resp:{ch["key"]}:{student}')
            _put(vdb, counts, 'challenge_responses', dict(
                id=rid, challenge_id=cid, student_email=_email(student), student_name=_name(student),
                response_text=text,
                created_at=_stamp(today + timedelta(days=ch['created_days'] + 1))))
            if student == ch['favourite']:  # the table holds one favourite pick per challenge
                _put(vdb, counts, 'challenge_ratings', dict(
                    id=_sid(f'rate:{ch["key"]}:{student}'), challenge_id=cid, response_id=rid,
                    rater_email=_email(teacher), is_favorite=1))


def seed_trophies_and_inbox(vdb, counts, today):
    for who, slug, name, icon in TROPHIES:
        _put(vdb, counts, 'trophies', dict(
            id=_sid(f'trophy:{who}:{slug}'), client_email=_email(who), slug=slug, name=name,
            icon=icon, description=f'Seeded test trophy: {name}'))
    threads = [
        ('welcome', 'haruka', 'kenji', 'Welcome to Autumn term', 'Studio B this Monday — bring water.', True),
        ('question', 'kenji', 'daniel', 'Question about Scene Work Lab', 'Can I bring a scene to work on?', True),
        ('absence', 'mei', 'haruka', 'Missing next Monday', 'Sorry — work trip, back Wednesday.', False),
    ]
    for key, sender, rcpt, subject, body, read in threads:
        _put(vdb, counts, 'inbox', dict(
            id=_sid('msg:' + key), sender_email=_email(sender), sender_name=_name(sender),
            recipient_email=_email(rcpt), subject=subject, body=body, is_read=int(read),
            created_at=_stamp(today - timedelta(days=1))))
    _put(vdb, counts, 'inbox_replies', dict(
        id=_sid('reply:question'), message_id=_sid('msg:question'), sender_email=_email('daniel'),
        sender_name=_name('daniel'), body='Yes! Bring two ideas to Wednesday.',
        created_at=_stamp(today)))


def seed_finances(vdb, counts, ids, today):
    for u in (x for x in USERS if x['identity'] == 'student'):
        for months_back in (1, 0):
            month = (today.month - months_back - 1) % 12 + 1
            year = today.year - (1 if today.month - months_back < 1 else 0)
            unpaid = months_back == 0 and not u['paid']
            _put(vdb, counts, 'member_payments', dict(
                id=_sid(f'pay:{u["key"]}:{year}-{month}'), client_id=ids[u['key']],
                amount=MONTHLY_FEE, payment_date=date(year, month, 1).isoformat(),
                payment_method='bank_transfer', status='pending' if unpaid else 'paid',
                period_month=month, period_year=year, notes='Seeded test payment'))
            if not unpaid:
                _put(vdb, counts, 'wealth_tapestry', dict(
                    id=_sid(f'rev:{u["key"]}:{year}-{month}'), entry_type='revenue',
                    category='subscription', amount=MONTHLY_FEE,
                    description=f'{u["name"]} — monthly fee', client_id=ids[u['key']]))
    for e in LEDGER_EXPENSES:
        _put(vdb, counts, 'wealth_tapestry', dict(
            id=_sid('exp:' + e['key']), entry_type='expense', category=e['category'],
            amount=e['amount'], description=e['desc'], is_recurring=int(e['recurring']),
            recurring_interval=e['interval'], expense_category=e['exp_category']))


def run(args):
    today = date.today()
    pdb = sqlite3.connect(PLATFORM_DB)
    vdb = sqlite3.connect(VESSEL_DB)
    counts = Counter()
    try:
        ids = seed_accounts(pdb, vdb, counts, not args.no_force_change)
        sessions = seed_classes_and_sessions(vdb, counts, ids, today)
        seed_attendance(vdb, counts, ids, sessions)
        seed_class_tracker(vdb, counts, ids, sessions)
        seed_challenges(vdb, counts, today)
        seed_trophies_and_inbox(vdb, counts, today)
        seed_finances(vdb, counts, ids, today)
        if args.dry_run:
            pdb.rollback()
            vdb.rollback()
        else:
            pdb.commit()
            vdb.commit()
    except sqlite3.Error as exc:
        pdb.rollback()
        vdb.rollback()
        raise SystemExit(f'Seed failed and was rolled back: {exc}') from exc
    finally:
        pdb.close()
        vdb.close()
    return counts


def main():
    refuse_in_production()
    parser = argparse.ArgumentParser(description='Seed Improvazilla local test data.')
    parser.add_argument('--dry-run', action='store_true', help='Run everything, then roll back.')
    parser.add_argument('--no-force-change', action='store_true',
                        help='Seeded accounts do NOT have to change password at first login.')
    args = parser.parse_args()
    for path in (PLATFORM_DB, VESSEL_DB):
        if not path.exists():
            sys.exit(f'Missing database: {path}')
    if not args.dry_run:
        backup_databases()
    counts = run(args)
    label = 'WOULD ADD' if args.dry_run else 'ADDED'
    print(f'{label}:')
    for table, n in sorted(counts.items()):
        print(f'  {table:22s} {n}')
    print(f'\nTest password for @{EMAIL_DOMAIN} accounts: {TEST_PASSWORD}')


if __name__ == '__main__':
    main()
