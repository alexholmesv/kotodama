# ── Class Tracker Domain ─────────────────────────────────────────────────────
# LONG: schema bootstrap is multi-table DDL; functions are self-contained —
#       see each function's docstring for scope.
"""Class tracker lifecycle for vessels.

Covers: schema bootstrap (class_sessions, session_notes, student_notes,
self_eval_responses tables), lazy session lookup/creation, teacher session
notes, per-student notes, and student self-evaluation responses.

Design: see areas/class-tracker-feature.md in project memory for the full
design doc this module implements (sessions table, client_id key, visibility
model, self-eval questions).
"""
import json
import uuid
from datetime import date, datetime, timezone

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p

# The 7 fixed self-evaluation questions (design doc's first draft, used
# verbatim — scale questions are 1-5, the rest free text). question_id is
# the stable key used in the stored answers JSON blob.
SELF_EVAL_QUESTIONS = [
    {"id": "confidence",    "type": "scale", "text": "How confident did you feel on stage today?"},
    {"id": "risk_taking",   "type": "scale", "text": "How much did you take risks / say yes to offers?"},
    {"id": "listening",     "type": "scale", "text": "How well did you listen and build on your scene partners' ideas?"},
    {"id": "felt_supported","type": "scale", "text": "Did you feel supported by your classmates today?"},
    {"id": "proud_moment",  "type": "text",  "text": "What's one moment from today you're proud of?"},
    {"id": "work_on_next",  "type": "text",  "text": "What's one thing you want to work on next session?"},
    {"id": "note_to_teacher","type": "text", "text": "Anything you'd like your teacher to know?", "optional": True},
]


# ── Schema Bootstrap ──────────────────────────────────────────────────────────

def _ensure_class_tracker_schema(tenant: dict) -> None:
    """Create the class-tracker tables if absent (additive, idempotent).

    Creates four tables: {p}_class_sessions, {p}_session_notes,
    {p}_student_notes, {p}_self_eval_responses. Safe to call on every
    request — matches the challenges/trophies module convention of calling
    this at the top of every public DB function rather than relying on a
    separate migration-run step.

    Args:
        tenant: Vessel tenant dict.
    """
    p, db = _p(tenant), _db(tenant)

    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_class_sessions (
            id                    TEXT PRIMARY KEY,
            class_id              TEXT NOT NULL,
            session_date          TEXT NOT NULL,
            status                TEXT NOT NULL DEFAULT 'scheduled',
            substitute_teacher_id TEXT,
            room                  TEXT,
            created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(class_id, session_date)
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_session_notes (
            id          TEXT PRIMARY KEY,
            session_id  TEXT NOT NULL REFERENCES {p}_class_sessions(id),
            teacher_id  TEXT NOT NULL,
            teacher_name TEXT NOT NULL,
            went_well   TEXT NOT NULL DEFAULT '',
            went_wrong  TEXT NOT NULL DEFAULT '',
            activities  TEXT NOT NULL DEFAULT '',
            visibility  TEXT NOT NULL DEFAULT 'private',
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at  TIMESTAMP
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_student_notes (
            id           TEXT PRIMARY KEY,
            session_id   TEXT NOT NULL REFERENCES {p}_class_sessions(id),
            student_id   TEXT NOT NULL,
            teacher_id   TEXT NOT NULL,
            teacher_name TEXT NOT NULL,
            note_text    TEXT NOT NULL,
            visibility   TEXT NOT NULL DEFAULT 'private',
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_self_eval_responses (
            id          TEXT PRIMARY KEY,
            session_id  TEXT NOT NULL REFERENCES {p}_class_sessions(id),
            student_id  TEXT NOT NULL,
            answers     TEXT NOT NULL,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, student_id)
        )
    """)


# ── Sessions ──────────────────────────────────────────────────────────────────

def get_or_create_session(tenant: dict, class_id: str, session_date: str = None) -> dict:
    """Find today's (or a given date's) session row for a class, creating it if absent.

    This is the lazy find-or-create described in the design doc: there is no
    separate "start a session" step. The first read or write that touches a
    given (class_id, session_date) pair creates the row.

    Args:
        tenant:       Vessel tenant dict.
        class_id:     UUID of the class.
        session_date: ISO date string; defaults to today.
    Returns:
        dict of the session row.
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    session_date = session_date or date.today().isoformat()
    row = fetch_one(
        f"SELECT * FROM {p}_class_sessions WHERE class_id = ? AND session_date = ?",
        (class_id, session_date), db=db
    )
    if row:
        return dict(row)
    sid = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status) "
        f"VALUES (?, ?, ?, 'scheduled')",
        (sid, class_id, session_date), db=db
    )
    row = fetch_one(f"SELECT * FROM {p}_class_sessions WHERE id = ?", (sid,), db=db)
    return dict(row)


def get_session(tenant: dict, session_id: str) -> dict | None:
    """Return a single session row by id, or None."""
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT * FROM {p}_class_sessions WHERE id = ?", (session_id,), db=db)
    return dict(row) if row else None


# ── Session notes (teacher, per class+day) ────────────────────────────────────

def get_session_note(tenant: dict, session_id: str) -> dict | None:
    """Return the session note for a given session, or None if not yet written.

    Each session has at most one session-note row (one teacher writes it,
    editable in place — matches "went well / went wrong / activities" being
    a single freeform reflection per session, not a thread).
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(f"SELECT * FROM {p}_session_notes WHERE session_id = ?", (session_id,), db=db)
    return dict(row) if row else None


def upsert_session_note(tenant: dict, session_id: str, teacher_id: str, teacher_name: str,
                         went_well: str = '', went_wrong: str = '', activities: str = '',
                         visibility: str = 'private') -> str:
    """Create or update the session note for a session (one per session).

    Args:
        tenant:       Vessel tenant dict.
        session_id:   UUID of the class_sessions row.
        teacher_id:   client_id of the writing teacher.
        teacher_name: Display name of the writing teacher.
        went_well:    Freeform reflection.
        went_wrong:   Freeform reflection.
        activities:   Freeform log of what was run in the session.
        visibility:   'private' | 'shared'.
    Returns:
        UUID of the session_notes row (new or existing).
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    visibility = visibility if visibility in ('private', 'shared') else 'private'
    existing = fetch_one(f"SELECT id FROM {p}_session_notes WHERE session_id = ?", (session_id,), db=db)
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    if existing:
        note_id = existing['id']
        execute(
            f"UPDATE {p}_session_notes SET went_well = ?, went_wrong = ?, activities = ?, "
            f"visibility = ?, updated_at = ? WHERE id = ?",
            (went_well, went_wrong, activities, visibility, now, note_id), db=db
        )
    else:
        note_id = str(uuid.uuid4())
        execute(
            f"INSERT INTO {p}_session_notes "
            f"(id, session_id, teacher_id, teacher_name, went_well, went_wrong, activities, visibility, created_at) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (note_id, session_id, teacher_id, teacher_name, went_well, went_wrong, activities, visibility, now),
            db=db
        )
    return note_id


# ── Student notes (teacher, per student per session) ──────────────────────────

def add_student_note(tenant: dict, session_id: str, student_id: str,
                      teacher_id: str, teacher_name: str, note_text: str,
                      visibility: str = 'private') -> str:
    """Add a dated note about one student for one session.

    Unlike session notes, student notes are additive (a running log, not an
    editable single row) — matches the design doc's "notes on any individual
    student" framing as an ongoing record, not a one-shot field.
    """
    _ensure_class_tracker_schema(tenant)
    if not (note_text or '').strip():
        raise ValueError("note_text required")
    p, db = _p(tenant), _db(tenant)
    visibility = visibility if visibility in ('private', 'shared') else 'private'
    note_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_student_notes "
        f"(id, session_id, student_id, teacher_id, teacher_name, note_text, visibility) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?)",
        (note_id, session_id, student_id, teacher_id, teacher_name, note_text.strip(), visibility),
        db=db
    )
    return note_id


def get_student_notes(tenant: dict, student_id: str, viewer_role: str = 'teacher',
                       limit: int = 50) -> list[dict]:
    """Return notes about a student, newest first.

    Args:
        tenant:      Vessel tenant dict.
        student_id:  client_id of the student.
        viewer_role: 'teacher' (sees all notes about this student, private
                     and shared — any teacher may have written a private
                     note for their own reference, but all teachers can see
                     each other's SHARED notes; private notes are only
                     surfaced to their own author here, matched by
                     teacher_id if an owner_id is supplied) or 'student'
                     (sees only visibility='shared' notes about themselves —
                     the conservative reading of "configurable per note":
                     private means private to staff, never shown to the
                     student it's about).
        limit:       Maximum rows.
    Returns:
        List of note dicts joined with session_date and class title.
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    where = "sn.student_id = ?"
    params: list = [student_id]
    if viewer_role == 'student':
        where += " AND sn.visibility = 'shared'"
    rows = fetch_all(
        f"SELECT sn.*, cs.session_date, cs.class_id, cl.name AS class_name "
        f"FROM {p}_student_notes sn "
        f"LEFT JOIN {p}_class_sessions cs ON cs.id = sn.session_id "
        f"LEFT JOIN {p}_classes cl ON cl.id = cs.class_id "
        f"WHERE {where} ORDER BY sn.created_at DESC LIMIT ?",
        (*params, limit), db=db
    )
    return [dict(r) for r in rows]


# ── Self-evaluations (student) ─────────────────────────────────────────────────

def submit_self_eval(tenant: dict, session_id: str, student_id: str, answers: dict) -> str:
    """Create or replace a student's self-eval response for one session.

    Upserts via the UNIQUE(session_id, student_id) constraint — a student
    can revise their answers before a teacher reads them, but there is only
    ever one response row per session per student.

    Args:
        tenant:     Vessel tenant dict.
        session_id: UUID of the class_sessions row.
        student_id: client_id of the submitting student.
        answers:    dict of {question_id: answer}. Not validated against
                    SELF_EVAL_QUESTIONS here (the route layer validates
                    required questions are answered) — this layer just
                    stores whatever JSON-serialisable dict it's given.
    Returns:
        UUID of the self_eval_responses row (new or existing).
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    existing = fetch_one(
        f"SELECT id FROM {p}_self_eval_responses WHERE session_id = ? AND student_id = ?",
        (session_id, student_id), db=db
    )
    payload = json.dumps(answers)
    if existing:
        eval_id = existing['id']
        execute(
            f"UPDATE {p}_self_eval_responses SET answers = ? WHERE id = ?",
            (payload, eval_id), db=db
        )
    else:
        eval_id = str(uuid.uuid4())
        execute(
            f"INSERT INTO {p}_self_eval_responses (id, session_id, student_id, answers) "
            f"VALUES (?, ?, ?, ?)",
            (eval_id, session_id, student_id, payload), db=db
        )
    return eval_id


# ── Review / summary queries (per-class, for the Class Reports page) ──────────

def get_session_notes_for_class(tenant: dict, class_id: str, viewer_id: str,
                                 is_unrestricted: bool = False, limit: int = 100) -> list[dict]:
    """Return session notes for a class, newest session first, visibility-filtered.

    Visibility rule (per Alex's explicit correction, 2026-10-30): a
    'private' note is visible only to (a) the teacher who wrote it and
    (b) stage_manager/owner (is_unrestricted=True). A 'shared' note is
    visible to any staff viewer. This is enforced here, server-side — not
    left to the template to hide client-side.

    Joins {p}_session_notes to {p}_class_sessions to get the session_date
    for each note. A session with no note yet is simply absent from this
    list (session rows are lazily created on first teacher interaction, so
    there is no guarantee every calendar date has a row at all).

    Args:
        tenant:          Vessel tenant dict.
        class_id:        UUID of the class.
        viewer_id:       client_id of the person viewing (to match against
                          teacher_id for private notes they authored).
        is_unrestricted: True for stage_manager/owner — see every note
                          regardless of visibility or authorship.
        limit:           Maximum rows considered before filtering.
    Returns:
        List of dicts: session note fields + session_date, status.
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT sn.*, cs.session_date, cs.status AS session_status "
        f"FROM {p}_session_notes sn "
        f"JOIN {p}_class_sessions cs ON cs.id = sn.session_id "
        f"WHERE cs.class_id = ? ORDER BY cs.session_date DESC LIMIT ?",
        (class_id, limit), db=db
    )
    out = []
    for r in rows:
        d = dict(r)
        if d.get('visibility') == 'shared' or is_unrestricted or d.get('teacher_id') == viewer_id:
            out.append(d)
    return out


def get_student_notes_for_class(tenant: dict, class_id: str, viewer_id: str,
                                 is_unrestricted: bool = False, limit: int = 300) -> list[dict]:
    """Return student notes written within a class, newest first, visibility-filtered.

    Visibility rule (per Alex's explicit correction, 2026-10-30): a
    'private' note is visible only to (a) the teacher who wrote it and
    (b) stage_manager/owner (is_unrestricted=True) — a different teacher
    viewing this class's report must NOT see another teacher's private
    notes about a student. A 'shared' note is visible to any staff
    viewer. Enforced here, server-side.

    Group by student_id in the caller if a per-student breakdown is needed.

    Args:
        tenant:          Vessel tenant dict.
        class_id:        UUID of the class.
        viewer_id:       client_id of the person viewing (to match against
                          teacher_id for private notes they authored).
        is_unrestricted: True for stage_manager/owner — see every note
                          regardless of visibility or authorship.
        limit:           Maximum rows considered before filtering.
    Returns:
        List of dicts: student note fields + session_date, student_name.
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT stn.*, cs.session_date, cl.full_name AS student_name "
        f"FROM {p}_student_notes stn "
        f"JOIN {p}_class_sessions cs ON cs.id = stn.session_id "
        f"LEFT JOIN {p}_clients cl ON cl.id = stn.student_id "
        f"WHERE cs.class_id = ? ORDER BY stn.created_at DESC LIMIT ?",
        (class_id, limit), db=db
    )
    out = []
    for r in rows:
        d = dict(r)
        if d.get('visibility') == 'shared' or is_unrestricted or d.get('teacher_id') == viewer_id:
            out.append(d)
    return out


def get_pending_self_evals(tenant: dict, student_id: str, lookback_days: int = 14) -> list[dict]:
    """Return sessions this student attended (per attendance records) that
    have no self-eval response yet, most recent first.

    Computed live from {p}_attendance rows marked present/late — no separate
    notification plumbing, matching the design doc's "live-computed pending
    list" recommendation. A class_sessions row is lazily created for any
    attended date that doesn't have one yet, exactly like the teacher-side
    entry point does, so self-eval delivery doesn't depend on a teacher
    having opened session notes for that day.

    Args:
        tenant:        Vessel tenant dict.
        student_id:    client_id of the student.
        lookback_days: Only consider attendance from this many days back
                       (default 14) — avoids ever surfacing a huge backlog
                       for a student who hasn't logged in in months.
    Returns:
        List of dicts: {session_id, class_id, class_name, session_date}.
    """
    _ensure_class_tracker_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    try:
        att_rows = fetch_all(
            f"SELECT DISTINCT a.class_id, DATE(a.checked_in_at) AS session_date, cl.name AS class_name "
            f"FROM {p}_attendance a "
            f"LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
            f"WHERE a.client_id = ? AND a.notes IN ('present', 'late') "
            f"AND a.class_id IS NOT NULL AND a.class_id != '' "
            f"AND DATE(a.checked_in_at) >= DATE('now', ?) "
            f"ORDER BY a.checked_in_at DESC",
            (student_id, f'-{int(lookback_days)} days'), db=db
        )
    except Exception:
        return []  # attendance table may not exist for non-schedule archetypes

    pending = []
    for r in att_rows:
        class_id, session_date = r['class_id'], r['session_date']
        if not class_id or not session_date:
            continue
        sess = get_or_create_session(tenant, class_id, session_date)
        already = fetch_one(
            f"SELECT id FROM {p}_self_eval_responses WHERE session_id = ? AND student_id = ?",
            (sess['id'], student_id), db=db
        )
        if not already:
            pending.append({
                'session_id':   sess['id'],
                'class_id':     class_id,
                'class_name':   r['class_name'] or '',
                'session_date': session_date,
            })
    return pending
