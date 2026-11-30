"""A student's own attendance history (19.11, 2026-11-30, Claude).

  GET /api/my/attendance -> {ok, attended, history: [{date, class_id, class_name, status}]}  (own records only)
"""
from flask import g, jsonify

from database import fetch_one
from vessel_engine.auth import require_vessel_auth
from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.attendance_history import ABSENT, student_history
from vessel_engine.routes import vessel_bp


@vessel_bp.route('/api/my/attendance', methods=['GET'])
@require_vessel_auth
def api_my_attendance():
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE lower(email) = lower(?)",
                    ((g.current_person or {}).get("email") or "",), db=_db(g.tenant))
    if not row:
        return jsonify({"ok": False, "error": "No student record for this account."}), 404
    history = student_history(g.tenant, row["id"])
    return jsonify({"ok": True, "history": history,
                    "attended": sum(1 for e in history if e["status"] != ABSENT)})
