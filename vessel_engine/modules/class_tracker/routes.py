"""Routes for Class Tracker feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('class_tracker') decorator.

Covers:
  - GET  /api/class-tracker/session       — find-or-create today's (or a given
                                             date's) session for a class, return
                                             its note + student notes (teacher)
  - POST /api/class-tracker/session-note   — upsert the session reflection
                                             (went well / went wrong / activities)
  - POST /api/class-tracker/student-note   — add a note about one student
  - GET  /api/class-tracker/student-notes/<student_id> — notes about a student
  - GET  /api/class-tracker/self-eval/pending   — this student's pending self-evals
  - GET  /api/class-tracker/self-eval/questions — the 7 fixed questions
  - POST /api/class-tracker/self-eval      — submit/revise a self-eval response

Teacher-facing endpoints are scoped server-side to the requester's own
classes (teachers only act on classes where they are the instructor,
stage managers/owners are unrestricted) — matches the existing scoping
pattern in vessel_engine/routes/schedule.py's attendance() route.
"""
from flask import abort, g, jsonify, request

from database import fetch_one
from vessel_engine.db import _db, _p, get_attendance_for_class, get_classes, log_action
from vessel_engine.auth import require_vessel_auth
from vessel_engine.modules import require_feature
from vessel_engine.modules.class_tracker.session_dates import NOT_A_SESSION, is_real_session
from vessel_engine.modules.class_tracker.db import (
    SELF_EVAL_QUESTIONS,
    add_student_note,
    get_or_create_session,
    get_pending_self_evals,
    get_session,
    get_session_note,
    get_session_notes_for_class,
    get_student_notes,
    get_student_notes_for_class,
    submit_self_eval,
    upsert_session_note,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


def _is_staff() -> bool:
    """True if the current identity is teacher/stage_manager/owner."""
    identity = g.current_identity or {}
    if identity.get('is_owner'):
        return True
    return (identity.get('identity_type') or '').strip().lower() in ('teacher', 'stage_manager')


def _teacher_owns_class(class_id: str) -> bool:
    """True if the current teacher is the instructor for class_id (staff
    other than plain teachers — stage_manager/owner — are unrestricted)."""
    identity = g.current_identity or {}
    if identity.get('is_owner') or (identity.get('identity_type') or '').lower() == 'stage_manager':
        return True
    if (identity.get('identity_type') or '').lower() != 'teacher':
        return False
    p, db = _p(g.tenant), _db(g.tenant)
    row = fetch_one(f"SELECT instructor FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    if not row:
        return False
    teacher_name = (g.current_person.get('full_name') or '').strip().lower()
    return (row['instructor'] or '').strip().lower() == teacher_name


@vessel_bp.route('/api/class-tracker/session', methods=['GET'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_session():
    """Find-or-create a class's session for a date (default today) and
    return it along with its session note and student notes.

    Query params: class_id (required), session_date (optional, ISO date).
    Staff only (teacher scoped to their own classes).
    """
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    class_id     = (request.args.get('class_id') or '').strip()
    session_date = (request.args.get('session_date') or '').strip() or None
    if not class_id:
        return jsonify({"ok": False, "error": "class_id required"}), 400
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403

    if not is_real_session(g.tenant, class_id, session_date):
        return jsonify({"ok": False, "error": NOT_A_SESSION}), 400
    sess = get_or_create_session(g.tenant, class_id, session_date)
    note = get_session_note(g.tenant, sess['id'])
    return jsonify({"ok": True, "session": sess, "note": note})


@vessel_bp.route('/api/class-tracker/session-note', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_session_note():
    """Create or update the session reflection note.

    Expects JSON: {class_id, session_date (opt), went_well, went_wrong,
    activities, visibility ('private'|'shared')}.
    """
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    data         = request.get_json(silent=True) or {}
    class_id     = (data.get('class_id') or '').strip()
    session_date = (data.get('session_date') or '').strip() or None
    if not class_id:
        return jsonify({"ok": False, "error": "class_id required"}), 400
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403

    if not is_real_session(g.tenant, class_id, session_date):
        return jsonify({"ok": False, "error": NOT_A_SESSION}), 400
    sess   = get_or_create_session(g.tenant, class_id, session_date)
    person = g.current_person
    note_id = upsert_session_note(
        g.tenant, sess['id'],
        teacher_id=person['id'], teacher_name=person.get('full_name', 'Teacher'),
        went_well=(data.get('went_well') or '').strip(),
        went_wrong=(data.get('went_wrong') or '').strip(),
        activities=(data.get('activities') or '').strip(),
        visibility=(data.get('visibility') or 'private').strip(),
    )
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'session_note_saved',
               f'Session note saved for class {class_id} ({sess["session_date"]})', request.remote_addr)
    return jsonify({"ok": True, "note_id": note_id})


@vessel_bp.route('/api/class-tracker/student-note', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_student_note():
    """Add a note about one student for a given class/session.

    Expects JSON: {class_id, student_id, session_date (opt), note_text,
    visibility ('private'|'shared')}.
    """
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    data         = request.get_json(silent=True) or {}
    class_id     = (data.get('class_id') or '').strip()
    student_id   = (data.get('student_id') or '').strip()
    session_date = (data.get('session_date') or '').strip() or None
    note_text    = (data.get('note_text') or '').strip()
    if not class_id or not student_id or not note_text:
        return jsonify({"ok": False, "error": "class_id, student_id and note_text required"}), 400
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403

    if not is_real_session(g.tenant, class_id, session_date):
        return jsonify({"ok": False, "error": NOT_A_SESSION}), 400
    sess   = get_or_create_session(g.tenant, class_id, session_date)
    person = g.current_person
    try:
        note_id = add_student_note(
            g.tenant, sess['id'], student_id,
            teacher_id=person['id'], teacher_name=person.get('full_name', 'Teacher'),
            note_text=note_text,
            visibility=(data.get('visibility') or 'private').strip(),
        )
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'student_note_added',
               f'Note added for student {student_id} ({sess["session_date"]})', request.remote_addr)
    return jsonify({"ok": True, "note_id": note_id})


@vessel_bp.route('/api/class-tracker/student-notes/<student_id>', methods=['GET'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_student_notes(student_id):
    """Return notes about a student.

    Staff see all notes (private + shared). A student viewing their own
    notes sees only visibility='shared' ones — private notes never reach
    the student they're about. A student requesting another student's
    notes is rejected.
    """
    identity = g.current_identity or {}
    person   = g.current_person
    if _is_staff():
        viewer_role = 'teacher'
    elif person and person.get('id') == student_id:
        viewer_role = 'student'
    else:
        return jsonify({"ok": False, "error": "Not permitted."}), 403

    notes = get_student_notes(g.tenant, student_id, viewer_role=viewer_role)
    return jsonify({"ok": True, "notes": notes})


@vessel_bp.route('/api/class-tracker/self-eval/questions', methods=['GET'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_self_eval_questions():
    """Return the 7 fixed self-evaluation questions."""
    return jsonify({"ok": True, "questions": SELF_EVAL_QUESTIONS})


@vessel_bp.route('/api/class-tracker/self-eval/pending', methods=['GET'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_self_eval_pending():
    """Return this student's pending (not-yet-submitted) self-evals."""
    person = g.current_person
    if not person:
        return jsonify({"ok": True, "pending": []})
    pending = get_pending_self_evals(g.tenant, person['id'])
    return jsonify({"ok": True, "pending": pending})


@vessel_bp.route('/api/class-tracker/self-eval', methods=['POST'])
@require_vessel_auth
@require_feature('class_tracker')
def api_class_tracker_self_eval_submit():
    """Submit (or revise) a self-eval response for one session.

    Expects JSON: {session_id, answers: {question_id: answer, ...}}.
    Required questions (all but any marked optional in SELF_EVAL_QUESTIONS)
    must be present and non-empty.
    """
    data       = request.get_json(silent=True) or {}
    session_id = (data.get('session_id') or '').strip()
    answers    = data.get('answers') or {}
    if not session_id or not isinstance(answers, dict):
        return jsonify({"ok": False, "error": "session_id and answers required"}), 400

    sess = get_session(g.tenant, session_id)
    if not sess:
        return jsonify({"ok": False, "error": "Session not found."}), 404

    missing = [
        q['id'] for q in SELF_EVAL_QUESTIONS
        if not q.get('optional') and not str(answers.get(q['id'], '')).strip()
    ]
    if missing:
        return jsonify({"ok": False, "error": f"Missing required answers: {', '.join(missing)}"}), 400

    person = g.current_person
    eval_id = submit_self_eval(g.tenant, session_id, person['id'], answers)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'self_eval_submitted',
               f'Self-eval submitted for session {session_id}', request.remote_addr)
    return jsonify({"ok": True, "eval_id": eval_id})


# ---------------------------------------------------------------------------
# Page route — Class Reports (teacher / stage_manager / owner review view)
# ---------------------------------------------------------------------------

@vessel_bp.route('/backstage/class-reports')
@require_vessel_auth
@require_feature('class_tracker')
def class_reports():
    """Render a read-only summary view: attendance, session-note history,
    and per-student note breakdowns, for every class the viewer can see.

    A plain teacher sees only classes where they're the instructor
    (matches _teacher_owns_class's scoping on the write routes). A
    stage_manager or owner sees every class. Students never reach this
    page at all (_is_staff() gates it below the feature flag).
    """
    if not _is_staff():
        abort(403)

    identity = g.current_identity or {}
    is_unrestricted = identity.get('is_owner') or (identity.get('identity_type') or '').lower() == 'stage_manager'
    teacher_name = (g.current_person.get('full_name') or '').strip().lower()

    all_classes = get_classes(g.tenant, include_inactive=True)
    if is_unrestricted:
        visible_classes = all_classes
    else:
        visible_classes = [c for c in all_classes if (c['instructor'] or '').strip().lower() == teacher_name]

    report_classes = []
    for c in visible_classes:
        class_id = c['id']

        att_rows = get_attendance_for_class(g.tenant, class_id, limit=500)
        att_counts = {'present': 0, 'late': 0, 'absent': 0}
        for r in att_rows:
            status = (r['notes'] or '').strip().lower()
            if status in att_counts:
                att_counts[status] += 1
        att_total = sum(att_counts.values())

        viewer_id = g.current_person.get('id')
        session_notes = get_session_notes_for_class(g.tenant, class_id, viewer_id, is_unrestricted=is_unrestricted)

        student_notes = get_student_notes_for_class(g.tenant, class_id, viewer_id, is_unrestricted=is_unrestricted)
        notes_by_student: dict = {}
        for n in student_notes:
            key = n['student_id']
            bucket = notes_by_student.setdefault(key, {
                'student_id': key,
                'student_name': n.get('student_name') or 'Unknown student',
                'notes': [],
            })
            bucket['notes'].append(n)

        report_classes.append({
            'id':            class_id,
            'title':         c['name'],
            'instructor':    c['instructor'] or '',
            'schedule':      f"{(c['schedule_day'] or '').strip()} {(c['schedule_time'] or '').strip()}".strip() or 'TBD',
            'is_active':     c['is_active'],
            'attendance':    att_counts,
            'attendance_total': att_total,
            'session_notes': session_notes,
            'student_notes_by_student': list(notes_by_student.values()),
        })

    # Money per class — only for owners / can_view_finances.
    class_money = None
    _ident = g.current_identity or {}
    from vessel_engine.auth import has_finance_access
    if has_finance_access(_ident):
        try:
            from vessel_engine.db import class_payments as _cp
            class_money = _cp.class_money(g.tenant)
        except Exception:
            class_money = {}
    return render_vessel_template(
        'class_reports.html',
        report_classes=report_classes,
        class_money=class_money,
        is_unrestricted_viewer=is_unrestricted,
        active_page='class_reports',
    )
