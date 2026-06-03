"""
Rayfitness seed script — migrates schema + inserts rich demo data.

Usage:
    python scripts/seed_rayfitness.py

Run from the kotodama project root.
"""
import os
import sys
import uuid
import sqlite3
from datetime import date, timedelta, datetime

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'instances', 'rayfitness', 'rayfitness.db')
P = 'rayfitness'


def _id(prefix=''):
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def connect():
    con = sqlite3.connect(os.path.abspath(DB_PATH))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


# ---------------------------------------------------------------------------
# Schema migration
# ---------------------------------------------------------------------------

def migrate(con):
    cur = con.cursor()

    # New columns on clients
    client_cols = [
        "sessions_purchased INTEGER DEFAULT 0",
        "sessions_used INTEGER DEFAULT 0",
        "payment_status TEXT DEFAULT 'pending'",
        "next_payment_due TEXT",
        "monthly_fee REAL DEFAULT 0",
    ]
    existing = {row[1] for row in cur.execute(f"PRAGMA table_info({P}_clients)")}
    for col_def in client_cols:
        col_name = col_def.split()[0]
        if col_name not in existing:
            cur.execute(f"ALTER TABLE {P}_clients ADD COLUMN {col_def}")
            print(f"  + Added {P}_clients.{col_name}")

    # New columns on classes — trainer_id FK
    class_cols = [
        "trainer_id TEXT",
        "class_color TEXT DEFAULT '#ea580c'",
    ]
    existing_cls = {row[1] for row in cur.execute(f"PRAGMA table_info({P}_classes)")}
    for col_def in class_cols:
        col_name = col_def.split()[0]
        if col_name not in existing_cls:
            cur.execute(f"ALTER TABLE {P}_classes ADD COLUMN {col_def}")
            print(f"  + Added {P}_classes.{col_name}")

    # member_payments table
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {P}_member_payments (
            id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL REFERENCES {P}_clients(id),
            amount REAL NOT NULL DEFAULT 0,
            sessions_purchased INTEGER DEFAULT 0,
            payment_date TEXT NOT NULL,
            payment_method TEXT DEFAULT 'cash',
            notes TEXT,
            status TEXT DEFAULT 'paid' CHECK (status IN ('paid', 'pending', 'overdue')),
            period_month INTEGER,
            period_year INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print(f"  ✓ {P}_member_payments table ready")

    con.commit()


# ---------------------------------------------------------------------------
# Wipe old seed rows (keep KamiSama / owner account)
# ---------------------------------------------------------------------------

def wipe(con):
    cur = con.cursor()
    # Keep the owner account (alexander.holmes)
    owner_row = cur.execute(
        f"SELECT id FROM {P}_clients WHERE email = 'alexander.holmes@gmail.com'"
    ).fetchone()
    owner_id = owner_row['id'] if owner_row else None

    # Clear data tables
    cur.execute(f"DELETE FROM {P}_member_payments")
    cur.execute(f"DELETE FROM {P}_wealth_tapestry")
    cur.execute(f"DELETE FROM {P}_attendance")
    cur.execute(f"DELETE FROM {P}_enrollments")
    cur.execute(f"DELETE FROM {P}_classes")
    if owner_id:
        cur.execute(f"DELETE FROM {P}_clients WHERE id != ?", (owner_id,))
    else:
        cur.execute(f"DELETE FROM {P}_clients")

    con.commit()
    print("  ✓ Old seed data cleared")
    return owner_id


# ---------------------------------------------------------------------------
# Seed data
# ---------------------------------------------------------------------------

TODAY = date.today()


def d(days_ago=0):
    """Return ISO date string offset from today."""
    return (TODAY - timedelta(days=days_ago)).isoformat()


def dt(days_ago=0, hour=9):
    """Return ISO datetime string."""
    return (datetime(TODAY.year, TODAY.month, TODAY.day, hour, 0)
            - timedelta(days=days_ago)).isoformat(sep=' ')


def seed(con, owner_id):
    cur = con.cursor()

    # ------------------------------------------------------------------
    # Trainers
    # ------------------------------------------------------------------
    trainers = [
        {
            'id': _id('tr_'), 'full_name': 'Ray Santos',
            'email': 'ray@rayfitness.com', 'phone': '+34 600 111 001',
            'bio': 'Head coach — 12 yrs strength & conditioning. NSCA-CPT certified.',
        },
        {
            'id': _id('tr_'), 'full_name': 'Maria González',
            'email': 'maria@rayfitness.com', 'phone': '+34 600 111 002',
            'bio': 'Yoga & Flexibility specialist. 500-hr RYT certification.',
        },
        {
            'id': _id('tr_'), 'full_name': 'Carlos Ruiz',
            'email': 'carlos@rayfitness.com', 'phone': '+34 600 111 003',
            'bio': 'HIIT & Cardio coach. Former competitive cyclist.',
        },
        {
            'id': _id('tr_'), 'full_name': 'Aisha Patel',
            'email': 'aisha@rayfitness.com', 'phone': '+34 600 111 004',
            'bio': 'Boxing & Combat fitness. Amateur boxing champion 2019.',
        },
    ]
    for t in trainers:
        cur.execute(
            f"INSERT INTO {P}_clients (id, full_name, email, phone, bio, identity, role_type, is_active) "
            f"VALUES (?, ?, ?, ?, ?, 'trainer', 'Trainer', 1)",
            (t['id'], t['full_name'], t['email'], t['phone'], t['bio'])
        )
    ray_id, maria_id, carlos_id, aisha_id = [t['id'] for t in trainers]
    print(f"  ✓ 4 trainers inserted")

    # ------------------------------------------------------------------
    # Classes (7 weekly sessions)
    # ------------------------------------------------------------------
    classes = [
        {
            'id': _id('cl_'), 'name': 'Morning Strength', 'trainer_id': ray_id,
            'instructor': 'Ray Santos', 'schedule_day': 'Monday',
            'schedule_time': '7:00 AM', 'capacity': 8, 'fee': '€50',
            'class_color': '#c2410c',
        },
        {
            'id': _id('cl_'), 'name': 'HIIT Blast', 'trainer_id': carlos_id,
            'instructor': 'Carlos Ruiz', 'schedule_day': 'Monday',
            'schedule_time': '6:00 PM', 'capacity': 12, 'fee': '€40',
            'class_color': '#0369a1',
        },
        {
            'id': _id('cl_'), 'name': 'Flow Yoga', 'trainer_id': maria_id,
            'instructor': 'María González', 'schedule_day': 'Tuesday',
            'schedule_time': '9:00 AM', 'capacity': 10, 'fee': '€35',
            'class_color': '#7c3aed',
        },
        {
            'id': _id('cl_'), 'name': 'Boxing Fundamentals', 'trainer_id': aisha_id,
            'instructor': 'Aisha Patel', 'schedule_day': 'Wednesday',
            'schedule_time': '7:00 AM', 'capacity': 8, 'fee': '€55',
            'class_color': '#b45309',
        },
        {
            'id': _id('cl_'), 'name': 'Evening Strength', 'trainer_id': ray_id,
            'instructor': 'Ray Santos', 'schedule_day': 'Thursday',
            'schedule_time': '7:00 PM', 'capacity': 8, 'fee': '€50',
            'class_color': '#c2410c',
        },
        {
            'id': _id('cl_'), 'name': 'Total Body HIIT', 'trainer_id': carlos_id,
            'instructor': 'Carlos Ruiz', 'schedule_day': 'Friday',
            'schedule_time': '8:00 AM', 'capacity': 12, 'fee': '€40',
            'class_color': '#0369a1',
        },
        {
            'id': _id('cl_'), 'name': 'Weekend Warriors', 'trainer_id': ray_id,
            'instructor': 'Ray Santos', 'schedule_day': 'Saturday',
            'schedule_time': '10:00 AM', 'capacity': 16, 'fee': '€45',
            'class_color': '#166534',
        },
    ]
    for c in classes:
        cur.execute(
            f"INSERT INTO {P}_classes "
            f"(id, name, trainer_id, instructor, schedule_day, schedule_time, capacity, fee, class_color, is_active) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (c['id'], c['name'], c['trainer_id'], c['instructor'],
             c['schedule_day'], c['schedule_time'], c['capacity'], c['fee'], c['class_color'])
        )
    mon_str, mon_hiit, tue_yoga, wed_box, thu_str, fri_hiit, sat_ww = [c['id'] for c in classes]
    print(f"  ✓ 7 classes inserted")

    # ------------------------------------------------------------------
    # Members (16 clients with varied payment status)
    # ------------------------------------------------------------------
    members = [
        # (full_name, email, phone, trainer_id, sessions_purchased, payment_status, next_due_offset, monthly_fee, enrolled_classes, is_active, created_days_ago)
        ('Sofia Martínez',   'sofia@email.com',    '+34 611 001', ray_id,    32, 'paid',    30,  150, [mon_str, thu_str], 1, 180),
        ('James Park',       'james@email.com',    '+34 611 002', carlos_id, 24, 'paid',    25,  120, [mon_hiit, fri_hiit], 1, 150),
        ('Elena Kovač',      'elena@email.com',    '+34 611 003', maria_id,  20, 'paid',    15,  110, [tue_yoga], 1, 120),
        ('Diego Morales',    'diego@email.com',    '+34 611 004', ray_id,    16, 'overdue', -5,  150, [mon_str], 1, 100),
        ('Priya Sharma',     'priya@email.com',    '+34 611 005', aisha_id,  12, 'paid',    20,  165, [wed_box], 1, 95),
        ('Tom Lindqvist',    'tom@email.com',      '+34 611 006', carlos_id,  8, 'overdue', -12, 120, [fri_hiit, sat_ww], 1, 90),
        ('Amara Diallo',     'amara@email.com',    '+34 611 007', maria_id,  28, 'paid',    10,  110, [tue_yoga, sat_ww], 1, 85),
        ('Marcos Ferreira',  'marcos@email.com',   '+34 611 008', ray_id,    20, 'pending',  3,  150, [mon_str, sat_ww], 1, 80),
        ('Yuki Tanaka',      'yuki@email.com',     '+34 611 009', aisha_id,  16, 'paid',    28, 165, [wed_box, sat_ww], 1, 75),
        ('Leila Hassan',     'leila@email.com',    '+34 611 010', maria_id,  12, 'paid',    18, 110, [tue_yoga], 1, 70),
        ('Bruno Costa',      'bruno@email.com',    '+34 611 011', carlos_id,  8, 'overdue', -8, 120, [mon_hiit], 1, 60),
        ('Natasha Ivanov',   'natasha@email.com',  '+34 611 012', ray_id,    24, 'paid',    22, 150, [thu_str, sat_ww], 1, 55),
        ('Kwame Asante',     'kwame@email.com',    '+34 611 013', aisha_id,   4, 'pending',  1, 165, [wed_box], 1, 45),
        ('Isabelle Dupont',  'isabelle@email.com', '+34 611 014', maria_id,  16, 'paid',    30, 110, [tue_yoga, sat_ww], 1, 40),
        ('Riku Mäkinen',     'riku@email.com',     '+34 611 015', carlos_id,  0, 'overdue', -20, 120, [], 0, 200),
        ('Ana Ribeiro',      'ana@email.com',      '+34 611 016', ray_id,    40, 'paid',    12, 150, [mon_str, thu_str, sat_ww], 1, 365),
    ]

    member_ids = []
    for (name, email, phone, tr_id, sessions, pay_status, due_offset, fee,
         enroll_cls, is_active, created_ago) in members:
        mid = _id('mb_')
        member_ids.append(mid)
        sessions_used = min(sessions, max(0, sessions - 4))  # simulate ~4 sessions remaining
        next_due = (TODAY + timedelta(days=due_offset)).isoformat()
        cur.execute(
            f"INSERT INTO {P}_clients "
            f"(id, full_name, email, phone, trainer_id, identity, role_type, is_active, "
            f"sessions_purchased, sessions_used, points, payment_status, next_payment_due, monthly_fee, "
            f"created_at) "
            f"VALUES (?, ?, ?, ?, ?, 'student', 'Patron', ?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, name, email, phone, tr_id, is_active,
             sessions, sessions_used, sessions_used,
             pay_status, next_due, fee,
             dt(created_ago, hour=10))
        )
        for cls_id in enroll_cls:
            cur.execute(
                f"INSERT OR IGNORE INTO {P}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                (_id('en_'), mid, cls_id)
            )
    print(f"  ✓ 16 members inserted")

    # ------------------------------------------------------------------
    # Attendance records (60 check-ins over past 90 days)
    # ------------------------------------------------------------------
    attendance_plan = [
        # (member_idx, class_id, days_ago)
        (0, mon_str, 2), (0, thu_str, 5), (0, mon_str, 9), (0, thu_str, 12),
        (0, mon_str, 16), (0, thu_str, 19), (0, sat_ww, 22), (0, mon_str, 23),
        (1, mon_hiit, 1), (1, fri_hiit, 4), (1, mon_hiit, 8), (1, fri_hiit, 11),
        (1, sat_ww, 15), (1, mon_hiit, 15), (1, fri_hiit, 18), (1, mon_hiit, 22),
        (2, tue_yoga, 2), (2, tue_yoga, 9), (2, tue_yoga, 16), (2, sat_ww, 20),
        (2, tue_yoga, 23), (2, tue_yoga, 30),
        (3, mon_str, 3), (3, mon_str, 10), (3, mon_str, 17),
        (4, wed_box, 1), (4, wed_box, 8), (4, wed_box, 15), (4, wed_box, 22),
        (5, fri_hiit, 4), (5, sat_ww, 8), (5, fri_hiit, 11),
        (6, tue_yoga, 3), (6, sat_ww, 7), (6, tue_yoga, 10), (6, sat_ww, 14),
        (6, tue_yoga, 17), (6, sat_ww, 21), (6, tue_yoga, 24),
        (7, mon_str, 2), (7, sat_ww, 6), (7, mon_str, 9),
        (8, wed_box, 1), (8, sat_ww, 5), (8, wed_box, 8), (8, sat_ww, 12),
        (8, wed_box, 15), (8, sat_ww, 19), (8, wed_box, 22),
        (9, tue_yoga, 5), (9, tue_yoga, 12), (9, tue_yoga, 19),
        (11, thu_str, 2), (11, sat_ww, 6), (11, thu_str, 9), (11, sat_ww, 13),
        (13, tue_yoga, 4), (13, sat_ww, 8), (13, tue_yoga, 11),
        (15, mon_str, 1), (15, thu_str, 4), (15, sat_ww, 7), (15, mon_str, 8),
        (15, thu_str, 11), (15, sat_ww, 14), (15, mon_str, 15), (15, thu_str, 18),
    ]

    hour_map = {
        mon_str: 7, mon_hiit: 18, tue_yoga: 9, wed_box: 7,
        thu_str: 19, fri_hiit: 8, sat_ww: 10,
    }
    for mem_idx, cls_id, days_ago in attendance_plan:
        if mem_idx >= len(member_ids):
            continue
        mid = member_ids[mem_idx]
        h = hour_map.get(cls_id, 9)
        cur.execute(
            f"INSERT INTO {P}_attendance (id, client_id, class_id, checked_in_at) VALUES (?, ?, ?, ?)",
            (_id('at_'), mid, cls_id, dt(days_ago, hour=h))
        )
    print(f"  ✓ {len(attendance_plan)} attendance records inserted")

    # ------------------------------------------------------------------
    # Member payment records
    # ------------------------------------------------------------------
    payment_plan = [
        # (member_idx, amount, sessions, days_ago, method, status, month, year)
        (0, 150, 8, 35, 'transfer', 'paid', 5, TODAY.year),
        (0, 150, 8, 65, 'transfer', 'paid', 4, TODAY.year),
        (1, 120, 8, 32, 'card', 'paid', 5, TODAY.year),
        (1, 120, 8, 62, 'card', 'paid', 4, TODAY.year),
        (2, 110, 4, 30, 'cash', 'paid', 5, TODAY.year),
        (2, 110, 4, 60, 'cash', 'paid', 4, TODAY.year),
        (3, 150, 8, 90, 'cash', 'paid', 3, TODAY.year),   # last payment was 90 days ago → overdue
        (4, 165, 4, 15, 'transfer', 'paid', 5, TODAY.year),
        (4, 165, 4, 45, 'transfer', 'paid', 4, TODAY.year),
        (5, 120, 4, 95, 'card', 'paid', 3, TODAY.year),   # overdue
        (6, 110, 8, 25, 'cash', 'paid', 5, TODAY.year),
        (6, 110, 8, 55, 'cash', 'paid', 4, TODAY.year),
        (7, 150, 8,  5, 'transfer', 'pending', 6, TODAY.year),  # just registered, pending
        (8, 165, 4, 10, 'card', 'paid', 6, TODAY.year),
        (8, 165, 4, 40, 'card', 'paid', 5, TODAY.year),
        (9, 110, 4, 20, 'cash', 'paid', 5, TODAY.year),
        (11, 150, 4, 12, 'transfer', 'paid', 6, TODAY.year),
        (11, 150, 4, 42, 'transfer', 'paid', 5, TODAY.year),
        (13, 110, 4, 8, 'cash', 'paid', 6, TODAY.year),
        (15, 150, 16, 20, 'transfer', 'paid', 5, TODAY.year),
        (15, 150, 16, 50, 'transfer', 'paid', 4, TODAY.year),
        (15, 150, 16, 80, 'transfer', 'paid', 3, TODAY.year),
    ]

    for (mem_idx, amount, sessions, days_ago, method, status, month, year) in payment_plan:
        if mem_idx >= len(member_ids):
            continue
        mid = member_ids[mem_idx]
        payment_date = (TODAY - timedelta(days=days_ago)).isoformat()
        cur.execute(
            f"INSERT INTO {P}_member_payments "
            f"(id, client_id, amount, sessions_purchased, payment_date, payment_method, status, period_month, period_year) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_id('py_'), mid, amount, sessions, payment_date, method, status, month, year)
        )
    print(f"  ✓ {len(payment_plan)} payment records inserted")

    # ------------------------------------------------------------------
    # Wealth tapestry (financials ledger) — 6 months of entries
    # ------------------------------------------------------------------
    wt_entries = [
        # (entry_type, category, amount, description, days_ago, client_idx)
        # --- May ---
        ('revenue', 'subscription', 150, 'Monthly membership — Sofia M.', 35, 0),
        ('revenue', 'subscription', 120, 'Monthly membership — James P.', 35, 1),
        ('revenue', 'subscription', 110, 'Monthly membership — Elena K.', 30, 2),
        ('revenue', 'subscription', 165, 'Monthly membership — Priya S.', 33, 4),
        ('revenue', 'subscription', 110, 'Monthly membership — Amara D.', 25, 6),
        ('revenue', 'one_time',      55, 'Drop-in session', 28, None),
        ('revenue', 'one_time',      50, 'Drop-in session', 26, None),
        ('expense', 'overhead',     800, 'Monthly gym rent', 32, None),
        ('expense', 'overhead',     220, 'Equipment maintenance', 29, None),
        ('expense', 'inventory',    180, 'Supplement stock replenishment', 27, None),
        # --- April ---
        ('revenue', 'subscription', 150, 'Monthly membership — Sofia M.', 65, 0),
        ('revenue', 'subscription', 120, 'Monthly membership — James P.', 65, 1),
        ('revenue', 'subscription', 110, 'Monthly membership — Elena K.', 60, 2),
        ('revenue', 'subscription', 165, 'Monthly membership — Priya S.', 63, 4),
        ('revenue', 'subscription', 150, 'Monthly membership — Ana R.', 62, 15),
        ('revenue', 'one_time',      55, 'Drop-in boxing session', 58, None),
        ('expense', 'overhead',     800, 'Monthly gym rent', 65, None),
        ('expense', 'overhead',     150, 'Insurance premium', 60, None),
        # --- March ---
        ('revenue', 'subscription', 150, 'Monthly membership — Sofia M.', 95, 0),
        ('revenue', 'subscription', 110, 'Monthly membership — Amara D.', 90, 6),
        ('revenue', 'subscription', 150, 'Monthly membership — Diego M.', 92, 3),
        ('revenue', 'subscription', 150, 'Monthly membership — Ana R.', 93, 15),
        ('revenue', 'one_time',      45, 'Weekend Warriors drop-in', 88, None),
        ('expense', 'overhead',     800, 'Monthly gym rent', 95, None),
        ('expense', 'inventory',    210, 'Boxing gloves & equipment', 91, None),
        # --- February ---
        ('revenue', 'subscription', 150, 'Monthly membership — Ana R.', 122, 15),
        ('revenue', 'subscription', 120, 'Monthly membership — James P.', 125, 1),
        ('revenue', 'one_time',      50, 'Intro personal training session', 118, None),
        ('expense', 'overhead',     800, 'Monthly gym rent', 125, None),
        ('expense', 'overhead',     300, 'New barbell set', 120, None),
        # --- January ---
        ('revenue', 'subscription', 150, 'Monthly membership — Ana R.', 152, 15),
        ('revenue', 'subscription', 110, 'Monthly membership — Elena K.', 150, 2),
        ('expense', 'overhead',     800, 'Monthly gym rent', 155, None),
        ('expense', 'overhead',     450, 'Annual membership software', 153, None),
        # --- June (current month) ---
        ('revenue', 'subscription', 165, 'Monthly membership — Yuki T.', 10, 8),
        ('revenue', 'subscription', 150, 'Monthly membership — Natasha I.', 12, 11),
        ('revenue', 'subscription', 110, 'Monthly membership — Isabelle D.', 8, 13),
        ('revenue', 'one_time',      55, 'Saturday warriors drop-in', 5, None),
        ('expense', 'overhead',     800, 'Monthly gym rent', 3, None),
    ]

    client_ids_map = {i: member_ids[i] for i in range(len(member_ids))}
    for (entry_type, category, amount, desc, days_ago, client_idx) in wt_entries:
        cid = client_ids_map.get(client_idx) if client_idx is not None else None
        cur.execute(
            f"INSERT INTO {P}_wealth_tapestry (id, entry_type, category, amount, description, client_id, recorded_at) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_id('wt_'), entry_type, category, amount, desc, cid, dt(days_ago, hour=12))
        )
    print(f"  ✓ {len(wt_entries)} wealth tapestry entries inserted")

    con.commit()
    print(f"\n  ✅ Seed complete. {len(members)} members, 7 classes, {len(attendance_plan)} check-ins,"
          f" {len(payment_plan)} payments, {len(wt_entries)} ledger entries.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    print(f"\n🌱 Seeding rayfitness ({DB_PATH})\n")
    con = connect()
    print("→ Running schema migration...")
    migrate(con)
    print("→ Wiping old seed data...")
    owner_id = wipe(con)
    print("→ Inserting seed data...")
    seed(con, owner_id)
    con.close()
    print("\n✨ Done.\n")
