"""Student Trophies endpoint (18.5): earned, up for grabs, and who took the exclusives.

  - GET /api/my/trophies       (gated by the trophy_scheme module)
  - GET /backstage/trophies    (Stage Manager, read-only catalog + recent exclusive winners)
"""
from flask import g, jsonify

from database import fetch_one
from vessel_engine.auth import require_sm_access, require_vessel_auth
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules import require_feature
from vessel_engine.modules.trophy_scheme.config import EXCLUSIVES, MODULE_ID, TROPHIES
from vessel_engine.modules.trophy_scheme.i18n import tr
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp


@vessel_bp.route("/api/my/trophies", methods=["GET"])
@require_vessel_auth
@require_feature(MODULE_ID)
def api_my_trophies():
    """Trophies the signed-in student has, 3 they could go for, and recent exclusive winners."""
    from vessel_engine.modules.trophy_scheme.dashboard import student_trophies
    from vessel_engine.modules.trophy_scheme.service import award_trophies
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE email = ?",
                    ((g.current_person or {}).get("email") or "",), db=_db(g.tenant))
    if not row:
        return jsonify({"ok": False, "code": "no_student_record", "error": "No student record for this account."}), 404
    award_trophies(g.tenant, row["id"])        # a page load is a good moment to catch anything just earned
    return jsonify({"ok": True, **student_trophies(g.tenant, row["id"])})


@vessel_bp.route("/backstage/trophies", methods=["GET"])
@require_sm_access
@require_feature(MODULE_ID)
def backstage_trophies():
    """Read-only list of every trophy: icon, how to earn it, points; exclusives with their recent winners."""
    from vessel_engine.modules.trophy_scheme.exclusive import holders
    def card(t):
        return {"slug": t["slug"], "icon": t["icon"], "name": tr(t["name"]), "description": tr(t["description"]),
                "points": t["points"]}
    winners = [{"slug": h["slug"], "moment": h["moment_label"], "holder": h["full_name"] or "", "when": h["created_at"]}
               for h in holders(g.tenant)[:12]]
    return render_vessel_template("trophies.html", active_page="trophies", open_trophies=[card(t) for t in TROPHIES],
                                  exclusives=[card(t) for t in EXCLUSIVES], winners=winners)
