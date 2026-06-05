"""
seed_bigyes_activity.py — Seed realistic activity data for BigYes vessel.

Populates:
  by_attendance          — class check-ins for enrolled students
  by_challenges          — live challenge prompts
  by_challenge_responses — student submissions
  by_challenge_ratings   — teacher favourites (determines winners)
  by_shows               — upcoming and past shows
  by_volunteer_shifts    — shift slots, some claimed by students

Run from the kotodama project root:
  source venv/bin/activate
  python scripts/seed_bigyes_activity.py

Safe to re-run: wipes existing activity rows and re-seeds cleanly.
To clear and re-seed a specific table only, pass its name as an argument:
  python scripts/seed_bigyes_activity.py enrollments
  python scripts/seed_bigyes_activity.py attendance
  python scripts/seed_bigyes_activity.py challenges
  python scripts/seed_bigyes_activity.py shifts
"""

import os
import sys
import uuid
import random
import sqlite3
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

VESSEL_DB = os.path.join('instances', 'bigyes', 'bigyes.db')
PREFIX    = 'by'

random.seed(99)  # reproducible runs

# ---------------------------------------------------------------------------
# Improv-flavoured challenge prompts
# ---------------------------------------------------------------------------
CHALLENGE_PROMPTS = [
    ("Warm-up",   "Your character just discovered they can talk to furniture. First thing they say?"),
    ("Easy",      "You're a mime who accidentally became visible. Explain the situation in one sentence."),
    ("Medium",    "You're a detective investigating a stolen Tuesday. What's your opening monologue?"),
    ("Easy",      "Give a TED talk on the importance of dramatic pauses. In two sentences."),
    ("Hard",      "Your character is the last person on Earth who still believes in elevator music. Make your case."),
    ("Medium",    "A penguin walks into your improv show. You must justify why it belongs there — in character."),
    ("Hard",      "You're a chef explaining molecular gastronomy to a ghost who only understands food from 1887."),
    ("Warm-up",   "Complete this sentence: 'I never thought I'd say this on stage, but...'"),
    ("Medium",    "Your character's superpower is knowing the exact calorie count of everything they see. Opening line?"),
    ("Easy",      "Describe the plot of Hamlet but every character is an accountant."),
]


def _now_offset(days: int = 0, hours: int = 0) -> str:
    dt = datetime.utcnow() - timedelta(days=days, hours=hours)
    return dt.isoformat()


def _id() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_students(db) -> list:
    return db.execute(
        f"SELECT id, full_name, email FROM {PREFIX}_clients "
        f"WHERE identity = 'student' AND is_active = 1"
    ).fetchall()


def get_teachers(db) -> list:
    return db.execute(
        f"SELECT id, full_name, email FROM {PREFIX}_clients "
        f"WHERE identity = 'teacher' AND is_active = 1"
    ).fetchall()


def get_classes(db) -> list:
    return db.execute(
        f"SELECT id, name FROM {PREFIX}_classes WHERE is_active = 1"
    ).fetchall()


def get_enrollments(db) -> list:
    """Return (client_id, class_id) pairs."""
    return db.execute(
        f"SELECT client_id, class_id FROM {PREFIX}_enrollments"
    ).fetchall()


# ---------------------------------------------------------------------------
# Seed functions
# ---------------------------------------------------------------------------

def ensure_enrollments(db, min_per_class: int = 4):
    """Guarantee every active class has at least ``min_per_class`` enrolled students.

    Safe to re-run: uses INSERT OR IGNORE so existing enrollments are preserved.
    Any class that already has enough students is skipped; classes with fewer
    than ``min_per_class`` students get topped up from the active student pool.

    Args:
        db:            Open SQLite connection with row_factory set.
        min_per_class: Minimum number of students each class should have (default 4).
    """
    students = get_students(db)
    classes  = get_classes(db)
    if not students or not classes:
        print("  [enrollments] no students or classes found — skipped")
        return

    # Build a set of (client_id, class_id) pairs already enrolled
    existing = {
        (r[0], r[1])
        for r in db.execute(f"SELECT client_id, class_id FROM {PREFIX}_enrollments").fetchall()
    }

    added = 0
    for cls in classes:
        # Count current enrollments for this class
        enrolled_ids = {e[0] for e in existing if e[1] == cls['id']}
        shortfall = min_per_class - len(enrolled_ids)
        if shortfall <= 0:
            continue
        # Pick unenrolled students to fill the gap
        pool = [s for s in students if s['id'] not in enrolled_ids]
        random.shuffle(pool)
        for s in pool[:shortfall]:
            db.execute(
                f"INSERT OR IGNORE INTO {PREFIX}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                (_id(), s['id'], cls['id'])
            )
            existing.add((s['id'], cls['id']))
            added += 1

    if added:
        db.commit()
        print(f"  [enrollments] {added} new enrollments added (≥{min_per_class} students per class)")
    else:
        print(f"  [enrollments] all classes already have ≥{min_per_class} students — no changes")


def seed_attendance(db):
    """Give each enrolled student 2–8 past check-ins per class."""
    ensure_enrollments(db)
    db.execute(f"DELETE FROM {PREFIX}_attendance")
    enrollments = get_enrollments(db)
    students_set = {r[0] for r in get_students(db)}
    added = 0
    for client_id, class_id in enrollments:
        if client_id not in students_set:
            continue
        count = random.randint(2, 8)
        for i in range(count):
            db.execute(
                f"INSERT INTO {PREFIX}_attendance (id, client_id, class_id, checked_in_at) "
                f"VALUES (?, ?, ?, ?)",
                (_id(), client_id, class_id, _now_offset(days=random.randint(1, 90)))
            )
            added += 1
    db.commit()
    print(f"  [attendance] {added} check-ins seeded")


def seed_challenges(db):
    """Seed 10 challenge prompts, attach responses from random students,
    and mark 1–2 responses per challenge as a teacher favourite (winner)."""
    db.execute(f"DELETE FROM {PREFIX}_challenge_ratings")
    db.execute(f"DELETE FROM {PREFIX}_challenge_responses")
    db.execute(f"DELETE FROM {PREFIX}_challenges")

    students = get_students(db)
    teachers = get_teachers(db)
    classes  = get_classes(db)

    if not students:
        print("  [challenges] no students found — run seed_bigyes.py first")
        return
    if not classes:
        print("  [challenges] no classes found — skipping")
        return

    challenges_added = responses_added = ratings_added = 0

    for i, (difficulty, prompt) in enumerate(CHALLENGE_PROMPTS):
        challenge_id = _id()
        class_id = classes[i % len(classes)]['id']
        deployed_days_ago = random.randint(3, 60)

        db.execute(
            f"INSERT INTO {PREFIX}_challenges (id, class_id, difficulty, prompt, deployed_at, is_active) "
            f"VALUES (?, ?, ?, ?, ?, 0)",
            (challenge_id, class_id, difficulty, prompt, _now_offset(days=deployed_days_ago))
        )
        challenges_added += 1

        # 40–80% of students respond
        responders = random.sample(students, k=max(1, int(len(students) * random.uniform(0.4, 0.8))))
        response_ids = []

        for student in responders:
            response_id = _id()
            db.execute(
                f"INSERT INTO {PREFIX}_challenge_responses "
                f"(id, challenge_id, student_id, response_text, submitted_at) "
                f"VALUES (?, ?, ?, ?, ?)",
                (
                    response_id, challenge_id, student['id'],
                    f"[seed] Response to: {prompt[:40]}…",
                    _now_offset(days=deployed_days_ago - 1, hours=random.randint(0, 5)),
                )
            )
            response_ids.append(response_id)
            responses_added += 1

        # Pick 1 winner per rater (UNIQUE constraint: challenge_id + rater_email)
        # Use a different teacher for each winner to stay within the constraint.
        if response_ids and teachers:
            winner_count = min(random.randint(1, 2), len(response_ids), len(teachers))
            winners  = random.sample(response_ids, winner_count)
            raters   = random.sample(teachers, winner_count)
            for w, rater in zip(winners, raters):
                db.execute(
                    f"INSERT OR IGNORE INTO {PREFIX}_challenge_ratings "
                    f"(id, challenge_id, response_id, rater_email, is_favorite, created_at) "
                    f"VALUES (?, ?, ?, ?, 1, ?)",
                    (_id(), challenge_id, w, rater['email'], _now_offset(days=deployed_days_ago - 1))
                )
                ratings_added += 1

    db.commit()
    print(f"  [challenges] {challenges_added} challenges · {responses_added} responses · {ratings_added} winners")


def seed_shifts(db):
    """Seed 6 shows (3 past, 3 upcoming) with 3 shift slots each.
    Assign ~half the volunteer students to shifts."""
    db.execute(f"DELETE FROM {PREFIX}_volunteer_shifts")

    # Check if by_shows exists and has rows; if not, insert seed shows
    shows = db.execute(f"SELECT id, title FROM {PREFIX}_shows ORDER BY date").fetchall()
    if not shows:
        show_titles = [
            "Armando Format Night", "Maestro Madness", "Short-Form Showcase",
            "Harold Night", "The Bat: Anniversary Show", "Improv Jam Session",
        ]
        offsets = [-30, -14, -7, 7, 14, 28]
        for title, offset in zip(show_titles, offsets):
            show_date = (datetime.utcnow() + timedelta(days=offset)).strftime('%Y-%m-%d')
            db.execute(
                f"INSERT OR IGNORE INTO {PREFIX}_shows (id, title, date, time, is_active) "
                f"VALUES (?, ?, ?, '20:30', 1)",
                (_id(), title, show_date)
            )
        db.commit()
        shows = db.execute(f"SELECT id, title FROM {PREFIX}_shows ORDER BY date").fetchall()
        print(f"  [shows] seeded {len(shows)} shows")

    students = get_students(db)
    volunteers = [s for s in students if random.random() > 0.3]  # ~70% are volunteers
    # Mark them as volunteers in by_clients
    for s in volunteers:
        db.execute(f"UPDATE {PREFIX}_clients SET is_volunteer = 1 WHERE id = ?", (s['id'],))

    roles = ['Door', 'Bar', 'House Manager']
    shifts_added = claimed = 0
    vol_pool = list(volunteers)

    for show in shows:
        for role in roles:
            shift_id = _id()
            # Assign a student to ~60% of slots
            student_id = None
            if vol_pool and random.random() < 0.6:
                student_id = random.choice(vol_pool)['id']

            db.execute(
                f"INSERT INTO {PREFIX}_volunteer_shifts "
                f"(id, show_id, role, student_id, status, created_at) "
                f"VALUES (?, ?, ?, ?, 'accepted', ?)",
                (shift_id, show['id'], role, student_id, _now_offset(days=random.randint(1, 20)))
            )
            shifts_added += 1
            if student_id:
                claimed += 1

    db.commit()
    print(f"  [shifts] {shifts_added} slots seeded · {claimed} claimed · {len(volunteers)} students marked as volunteers")


def update_points(db):
    """Recompute yes_and_points for every student from seeded activity."""
    students = get_students(db)
    updated = 0
    for s in students:
        sid = s['id']
        att = db.execute(
            f"SELECT COUNT(*) AS n FROM {PREFIX}_attendance WHERE client_id = ?", (sid,)
        ).fetchone()['n']
        resp = db.execute(
            f"SELECT COUNT(*) AS n FROM {PREFIX}_challenge_responses WHERE student_id = ?", (sid,)
        ).fetchone()['n']
        wins = db.execute(
            f"SELECT COUNT(*) AS n FROM {PREFIX}_challenge_ratings r "
            f"JOIN {PREFIX}_challenge_responses cr ON cr.id = r.response_id "
            f"WHERE cr.student_id = ? AND r.is_favorite = 1", (sid,)
        ).fetchone()['n']
        shifts = db.execute(
            f"SELECT COUNT(*) AS n FROM {PREFIX}_volunteer_shifts "
            f"WHERE student_id = ? AND status = 'accepted'", (sid,)
        ).fetchone()['n']

        pts = att * 10 + resp * 1 + wins * 10 + shifts * 20
        db.execute(
            f"UPDATE {PREFIX}_clients SET points = ? WHERE id = ?", (pts, sid)
        )
        updated += 1
    db.commit()
    print(f"  [points] recalculated for {updated} students")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    target = sys.argv[1].lower() if len(sys.argv) > 1 else 'all'
    db = sqlite3.connect(VESSEL_DB)
    db.row_factory = sqlite3.Row

    print(f"\nSeeding BigYes activity data (target: {target})\n")

    if target in ('all', 'enrollments'):
        ensure_enrollments(db)
    if target in ('all', 'attendance'):
        seed_attendance(db)
    if target in ('all', 'challenges'):
        seed_challenges(db)
    if target in ('all', 'shifts'):
        seed_shifts(db)
    if target in ('all',):
        update_points(db)

    db.close()
    print("\n✓ Done. Restart the server if it caches DB connections.\n")
    print("Test logins (password: yesand123):")
    print("  Stage Manager : maya@bigyes.local")
    print("  Teacher       : james@bigyes.local")
    print("  Student       : lucas@bigyes.local  (high activity)")
    print("  Student       : emma@bigyes.local")


if __name__ == '__main__':
    main()
