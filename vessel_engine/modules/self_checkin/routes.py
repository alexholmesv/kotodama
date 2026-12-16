"""Self check-in endpoints (18.7). All gated by the self_checkin module.

  GET  /api/my/checkin                       student: today's classes whose check-in window is open now
  POST /api/my/checkin   {class_id, code}    student: check in with the teacher's improv word (case-insensitive)
  GET  /api/class/<id>/checkin-code          teacher of that class / stage manager / owner: today's code + window
  GET  /api/checkin-codes/today              staff dashboard: today's classes, each code from 1 hour before the start
                                             until check-in closes (teachers: their classes; stage managers/owners: all)
  GET  /api/attendance-sheet/self?class_id=&date=   staff: who checked in on their own, when (stage managers/owners also get the IP)
"""
from datetime import date

from flask import g, jsonify, request

from database import fetch_one
from vessel_engine.routes import vessel_bp  # first: importing the routes package sets up class_tracker without a circular import
from vessel_engine.auth import require_vessel_auth
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules import require_feature
from vessel_engine.modules.class_tracker.routes import _is_staff, _teacher_owns_class
from vessel_engine.modules.self_checkin import service as svc
from vessel_engine.modules.self_checkin.config import MODULE_ID
from vessel_engine.staff_roles import is_admin

_STATUS = {svc.NOT_AVAILABLE: 403, svc.NO_SESSION: 400, svc.TOO_EARLY: 400, svc.TOO_LATE: 400,
           svc.WRONG_CODE: 400, svc.LOCKED: 429, svc.ALREADY: 409, svc.MARKED_ABSENT: 409}


def _my_client_id():
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE email = ?",
                    ((g.current_person or {}).get("email") or "",), db=_db(g.tenant))
    return row["id"] if row else None


def _ip():
    return (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote_addr or None)


def _is_manager() -> bool:
    return is_admin(g.current_identity)


@vessel_bp.route("/api/my/checkin", methods=["GET"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_my_checkin_open():
    cid = _my_client_id()
    if not cid:
        return jsonify({"ok": False, "code": "no_student_record", "error": "No student record for this account."}), 404
    return jsonify({"ok": True, "classes": svc.open_classes(g.tenant, cid)})


@vessel_bp.route("/api/my/checkin", methods=["POST"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_my_checkin():
    cid = _my_client_id()
    if not cid:
        return jsonify({"ok": False, "code": "no_student_record", "error": "No student record for this account."}), 404
    d = request.get_json(silent=True) or {}
    try:
        res = svc.check_in(g.tenant, cid, str(d.get("class_id") or ""), str(d.get("code") or ""), _ip())
    except svc.CheckInError as e:
        return jsonify({"ok": False, "code": e.code, "error": e.message, **e.extra}), _STATUS.get(e.code, 400)
    return jsonify({"ok": True, **res})


@vessel_bp.route("/api/class/<class_id>/checkin-code", methods=["GET"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_class_checkin_code(class_id):
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    if not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403
    cls = fetch_one(f"SELECT * FROM {_p(g.tenant)}_classes WHERE id = ?", (class_id,), db=_db(g.tenant))
    if not cls or cls.get("deleted_at"):
        return jsonify({"ok": False, "error": "Class not found."}), 404
    day = svc.now_local().date().isoformat()
    w = svc.window(cls["schedule_time"], day)
    return jsonify({"ok": True, "date": day, "code": svc.get_or_create_code(g.tenant, class_id, day),
                    "opens_at": w[0].isoformat() if w else None, "closes_at": w[1].isoformat() if w else None})


def _teaches(cls: dict) -> bool:
    """True when the signed-in person is the class's instructor, by name. ImprovazApp's KamiSama (the demo owner)
    is a super user who sees every class but teaches none (Alex, 2026-12-16), so it never gets "YOUR CLASS"."""
    from vessel_engine.test_accounts import is_demo_owner
    person = g.current_person or {}
    if is_demo_owner(person, g.current_identity):
        return False
    me = (person.get("full_name") or "").strip().lower()
    return bool(me) and (cls.get("instructor") or "").strip().lower() == me


@vessel_bp.route("/api/checkin-codes/today", methods=["GET"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_checkin_codes_today():
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    see_all = _is_manager()
    rows = svc.staff_codes(g.tenant, lambda c: see_all or _teaches(c), _teaches)
    return jsonify({"ok": True, "classes": rows})


@vessel_bp.route("/api/attendance-sheet/self", methods=["GET"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_attendance_self():
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    class_id, day = (request.args.get("class_id") or "").strip(), (request.args.get("date") or "").strip()
    try:
        date.fromisoformat(day)
    except ValueError:
        return jsonify({"ok": False, "error": "date must be YYYY-MM-DD"}), 400
    if not class_id or not _teacher_owns_class(class_id):
        return jsonify({"ok": False, "error": "Not your class."}), 403
    from vessel_engine.modules.self_checkin import db as cdb
    cdb.ensure_schema(g.tenant)
    show_ip = _is_manager()
    rows = [{"client_id": r["client_id"], "at": r["checked_in_at"], **({"ip": r["ip"]} if show_ip else {})}
            for r in cdb.self_checkins_for(g.tenant, class_id, day)]
    return jsonify({"ok": True, "self_checkins": rows})
