"""
seed_bigyes.py — Seed 30+ BigYes vessel users across all roles.

Inserts into:
  kotodama.db  → persons, identities (central auth)
  instances/bigyes/bigyes.db → by_clients (vessel member data)

Run from the kotodama project root:
  source venv/bin/activate
  python scripts/seed_bigyes.py

Safe to re-run: skips persons that already exist by email.
"""
import os
import sys
import uuid
import sqlite3
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

import bcrypt

PLATFORM_DB = os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')
VESSEL_DB   = os.path.join('instances', 'bigyes', 'bigyes.db')
TENANT_SLUG = 'bigyes'
PREFIX      = 'by'
DEFAULT_PW  = 'yesand123'

# ---------------------------------------------------------------------------
# User seed data — 3 SMs · 10 Teachers · 17 Students = 30 total
# identity_type: stage_manager | teacher | student
# role_type:     Stage_Manager | Company_Player | Mocatriz | Patron
# ---------------------------------------------------------------------------
SEED_USERS = [
    # ── Stage Managers ──────────────────────────────────────────────────────
    {'full_name': 'Maya Chen',        'email': 'maya@bigyes.local',    'identity_type': 'stage_manager', 'role_type': 'Stage_Manager', 'identity': 'stage_manager'},
    {'full_name': 'Leo Sandoval',     'email': 'leo@bigyes.local',     'identity_type': 'stage_manager', 'role_type': 'Stage_Manager', 'identity': 'stage_manager'},
    {'full_name': 'Priya Nair',       'email': 'priya@bigyes.local',   'identity_type': 'stage_manager', 'role_type': 'Stage_Manager', 'identity': 'stage_manager'},

    # ── Teachers ────────────────────────────────────────────────────────────
    {'full_name': 'James Okafor',     'email': 'james@bigyes.local',   'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},
    {'full_name': 'Sofia Muñoz',      'email': 'sofia@bigyes.local',   'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},
    {'full_name': 'Ben Ito',          'email': 'ben@bigyes.local',     'identity_type': 'teacher', 'role_type': 'Mocatriz',       'identity': 'teacher'},
    {'full_name': 'Amara Diallo',     'email': 'amara@bigyes.local',   'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},
    {'full_name': 'Tom Eriksen',      'email': 'tom@bigyes.local',     'identity_type': 'teacher', 'role_type': 'Mocatriz',       'identity': 'teacher'},
    {'full_name': 'Chloe Dupont',     'email': 'chloe@bigyes.local',   'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},
    {'full_name': 'Ravi Patel',       'email': 'ravi@bigyes.local',    'identity_type': 'teacher', 'role_type': 'Mocatriz',       'identity': 'teacher'},
    {'full_name': 'Nadia Kowalski',   'email': 'nadia@bigyes.local',   'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},
    {'full_name': 'Marcus Vega',      'email': 'marcus@bigyes.local',  'identity_type': 'teacher', 'role_type': 'Mocatriz',       'identity': 'teacher'},
    {'full_name': 'Ingrid Larsson',   'email': 'ingrid@bigyes.local',  'identity_type': 'teacher', 'role_type': 'Company_Player', 'identity': 'teacher'},

    # ── Students ────────────────────────────────────────────────────────────
    {'full_name': 'Lucas Ferreira',   'email': 'lucas@bigyes.local',   'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Emma Wilson',      'email': 'emma@bigyes.local',    'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Kai Nakamura',     'email': 'kai@bigyes.local',     'identity_type': 'student', 'role_type': 'Mocatriz',       'identity': 'student'},
    {'full_name': 'Aisha Rahman',     'email': 'aisha@bigyes.local',   'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Diego Torres',     'email': 'diego@bigyes.local',   'identity_type': 'student', 'role_type': 'Company_Player', 'identity': 'student'},
    {'full_name': 'Yuki Tanaka',      'email': 'yuki@bigyes.local',    'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Fatima Al-Hassan', 'email': 'fatima@bigyes.local',  'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Oliver Smith',     'email': 'oliver@bigyes.local',  'identity_type': 'student', 'role_type': 'Company_Player', 'identity': 'student'},
    {'full_name': 'Zara Obi',         'email': 'zara@bigyes.local',    'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Mateo García',     'email': 'mateo@bigyes.local',   'identity_type': 'student', 'role_type': 'Mocatriz',       'identity': 'student'},
    {'full_name': 'Hana Suzuki',      'email': 'hana@bigyes.local',    'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Chris Adeyemi',    'email': 'chris@bigyes.local',   'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Sara Lindström',   'email': 'sara@bigyes.local',    'identity_type': 'student', 'role_type': 'Company_Player', 'identity': 'student'},
    {'full_name': 'Jordan Kim',       'email': 'jordan@bigyes.local',  'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Leila Mansouri',   'email': 'leila@bigyes.local',   'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Nico Bianchi',     'email': 'nico@bigyes.local',    'identity_type': 'student', 'role_type': 'Company_Player', 'identity': 'student'},
    {'full_name': 'Amelia Foster',    'email': 'amelia@bigyes.local',  'identity_type': 'student', 'role_type': 'Patron',         'identity': 'student'},
    {'full_name': 'Sven Holmberg',    'email': 'sven@bigyes.local',    'identity_type': 'student', 'role_type': 'Mocatriz',       'identity': 'student'},
]


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12)).decode()


def seed():
    pw_hash = _hash(DEFAULT_PW)
    now = datetime.utcnow().isoformat()

    platform_db = sqlite3.connect(PLATFORM_DB)
    platform_db.row_factory = sqlite3.Row
    vessel_db   = sqlite3.connect(VESSEL_DB)
    vessel_db.row_factory = sqlite3.Row

    added = skipped = 0

    for u in SEED_USERS:
        email = u['email']

        # ── Skip if person already in central DB ────────────────────────────
        existing = platform_db.execute(
            "SELECT id FROM persons WHERE email = ?", (email,)
        ).fetchone()

        if existing:
            person_id = existing['id']
            print(f"  [skip] {email} already in persons (id={person_id})")
        else:
            person_id = str(uuid.uuid4())
            platform_db.execute(
                "INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) "
                "VALUES (?, ?, ?, ?, 'tenant_user', 1, ?)",
                (person_id, email, pw_hash, u['full_name'], now)
            )

            is_owner = 0
            can_view_finances = 0
            platform_db.execute(
                "INSERT OR IGNORE INTO identities "
                "(id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), person_id, TENANT_SLUG,
                 u['identity_type'], can_view_finances, is_owner, now)
            )
            print(f"  [add]  {email} → {u['identity_type']}")
            added += 1

        # ── Sync to vessel by_clients (upsert by email) ─────────────────────
        existing_client = vessel_db.execute(
            f"SELECT id FROM {PREFIX}_clients WHERE email = ?", (email,)
        ).fetchone()

        if not existing_client:
            client_id = str(uuid.uuid4())
            vessel_db.execute(
                f"INSERT INTO {PREFIX}_clients "
                f"(id, full_name, email, identity, role_type, is_volunteer, points, "
                f"must_change_password, is_active, created_at) "
                f"VALUES (?, ?, ?, ?, ?, 0, 0, 1, 1, ?)",
                (client_id, u['full_name'], email, u['identity'], u['role_type'], now)
            )
        else:
            # Keep vessel data in sync if identity/role_type changed
            vessel_db.execute(
                f"UPDATE {PREFIX}_clients SET identity=?, role_type=? WHERE email=?",
                (u['identity'], u['role_type'], email)
            )

    platform_db.commit()
    vessel_db.commit()

    # ── Seed enrollments ─────────────────────────────────────────────────────
    _seed_enrollments(vessel_db)

    platform_db.close()
    vessel_db.close()

    print(f"\n✓ Done — {added} new users added, {len(SEED_USERS) - added} already existed.")
    print(f"  Password for all: {DEFAULT_PW}")
    print(f"  All have must_change_password=1")


def _seed_enrollments(vessel_db):
    """Assign students (and teachers) to classes so the UI has real data.

    Strategy: fetch all classes and all non-SM clients, then distribute
    students across classes with some overlap (each student enrolled in 1–3
    classes, each class gets 3–10 students).
    """
    classes = vessel_db.execute(
        f"SELECT id, name FROM {PREFIX}_classes WHERE is_active = 1"
    ).fetchall()
    clients = vessel_db.execute(
        f"SELECT id, identity FROM {PREFIX}_clients WHERE is_active = 1 AND identity != 'stage_manager'"
    ).fetchall()

    if not classes or not clients:
        print("  [enrollments] no classes or clients — skipping")
        return

    existing = set()
    for row in vessel_db.execute(f"SELECT client_id || ':' || class_id FROM {PREFIX}_enrollments"):
        existing.add(row[0])

    students = [c for c in clients if c[1] == 'student']
    teachers = [c for c in clients if c[1] == 'teacher']
    added_e = 0

    import random
    random.seed(42)  # reproducible

    # Assign each teacher to 1–2 classes as lead (enrolled)
    for i, teacher in enumerate(teachers):
        for cls in random.sample(classes, min(2, len(classes))):
            key = f"{teacher[0]}:{cls[0]}"
            if key not in existing:
                vessel_db.execute(
                    f"INSERT OR IGNORE INTO {PREFIX}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                    (str(uuid.uuid4()), teacher[0], cls[0])
                )
                existing.add(key)
                added_e += 1

    # Assign each student to 1–3 classes
    for student in students:
        count = random.randint(1, 3)
        for cls in random.sample(classes, min(count, len(classes))):
            key = f"{student[0]}:{cls[0]}"
            if key not in existing:
                vessel_db.execute(
                    f"INSERT OR IGNORE INTO {PREFIX}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                    (str(uuid.uuid4()), student[0], cls[0])
                )
                existing.add(key)
                added_e += 1

    vessel_db.commit()
    print(f"  [enrollments] {added_e} new enrollment(s) seeded across {len(classes)} classes")


if __name__ == '__main__':
    seed()
