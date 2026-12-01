"""Students of one class: list, enrol and remove, one or many (Stage Manager / owner only).

  GET  /api/classes/<class_id>/students
  POST /api/classes/<class_id>/students/enroll  {student_ids: [...], allow_over_capacity: bool}
  POST /api/classes/<class_id>/students/remove  {student_ids: [...]}

Every success returns {ok, capacity, enrolled: [...], available: [...], changed: n}. Enrolling past
the class capacity answers 409 {code: "over_capacity", over, capacity} until the caller confirms.
"""
from flask import g, jsonify, request

from vessel_engine.auth import require_sm_access
from vessel_engine.db import get_class, log_action
from vessel_engine.db.enrollments import enroll_students, get_class_students, remove_students
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

MAX_IDS_PER_REQUEST = 500


def _error(message: str, status: int, **extra):
    return jsonify({"ok": False, "error": message, **extra}), status


def _live_class(class_id: str) -> dict | None:
    cls = get_class(g.tenant, class_id)
    return None if not cls or cls.get('deleted_at') else cls


def _requested_ids(body: dict) -> list[str]:
    """The distinct student ids in the request body, in order; [] when missing or malformed."""
    ids = body.get('student_ids')
    if not isinstance(ids, list) or len(ids) > MAX_IDS_PER_REQUEST:
        return []
    if not all(isinstance(i, str) and i.strip() for i in ids):
        return []
    return list(dict.fromkeys(i.strip() for i in ids))


def _roster_reply(cls: dict, changed: int = 0):
    roster = get_class_students(g.tenant, cls['id'])
    return jsonify({"ok": True, "capacity": cls.get('capacity') or 0, "changed": changed, **roster})


def _log_change(action: str, verb: str, cls: dict, names: list[str]) -> None:
    email, name, role = _actor()
    log_action(g.tenant, email, name, role, action,
               f'{verb} "{cls["name"]}": {", ".join(names)}', request.remote_addr)


@vessel_bp.route('/api/classes/<class_id>/students', methods=['GET'])
@require_sm_access
def api_class_roster(class_id):
    cls = _live_class(class_id)
    if not cls:
        return _error("Class not found.", 404)
    return _roster_reply(cls)


@vessel_bp.route('/api/classes/<class_id>/students/enroll', methods=['POST'])
@require_sm_access
def api_class_roster_enroll(class_id):
    cls = _live_class(class_id)
    if not cls:
        return _error("Class not found.", 404)
    body = request.get_json(silent=True) or {}
    ids = _requested_ids(body)
    if not ids:
        return _error("student_ids must be a non-empty list.", 400)
    roster = get_class_students(g.tenant, class_id)
    available = {s['id']: s['name'] for s in roster['available']}
    enrolled = {s['id'] for s in roster['enrolled']}
    if any(i not in available and i not in enrolled for i in ids):
        return _error("Someone on that list can't be enrolled. Reload and try again.", 400)
    new_ids = [i for i in ids if i in available]
    capacity = cls.get('capacity') or 0
    over = len(enrolled) + len(new_ids) - capacity
    if new_ids and capacity and over > 0 and body.get('allow_over_capacity') is not True:
        return _error("Over capacity.", 409, code="over_capacity", over=over, capacity=capacity)
    if new_ids:
        enroll_students(g.tenant, class_id, new_ids)
        _log_change('class_enrolled', 'Enrolled in', cls, [available[i] for i in new_ids])
    return _roster_reply(cls, len(new_ids))


@vessel_bp.route('/api/classes/<class_id>/students/remove', methods=['POST'])
@require_sm_access
def api_class_roster_remove(class_id):
    cls = _live_class(class_id)
    if not cls:
        return _error("Class not found.", 404)
    ids = _requested_ids(request.get_json(silent=True) or {})
    if not ids:
        return _error("student_ids must be a non-empty list.", 400)
    names = {s['id']: s['name'] for s in get_class_students(g.tenant, class_id)['enrolled']}
    gone = [i for i in ids if i in names]
    if gone:
        remove_students(g.tenant, class_id, gone)
        _log_change('class_unenrolled', 'Removed from', cls, [names[i] for i in gone])
    return _roster_reply(cls, len(gone))
