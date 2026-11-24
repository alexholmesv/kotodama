"""The Showcases dashboard (Stage menu): one card per active class with its units.

  - GET /showcases               — the page (staff: teacher, stage manager, owner; teachers see it read-only)
  - GET /api/showcases/overview  — {classes: [...], can_edit}

Changes are made with the existing unit and showcase routes (routes.py, routes_showcase.py).
"""
from flask import abort, g, jsonify

from vessel_engine.auth import require_vessel_auth
from vessel_engine.modules import require_feature
from vessel_engine.modules.showcases.dashboard import showcase_dashboard
from vessel_engine.modules.showcases.routes import _is_staff
from vessel_engine.modules.showcases.summary import _can_override as _can_edit
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp


@vessel_bp.route("/showcases", methods=["GET"])
@require_vessel_auth
@require_feature("showcases")
def showcases_page():
    """The dashboard page. Students get a 403."""
    if not _is_staff():
        abort(403)
    return render_vessel_template("showcases.html", can_edit=_can_edit())


@vessel_bp.route("/api/showcases/overview", methods=["GET"])
@require_vessel_auth
@require_feature("showcases")
def api_showcases_overview():
    """Every active class with its showcase units and their live numbers. Staff only."""
    if not _is_staff():
        return jsonify({"ok": False, "error": "Staff only."}), 403
    return jsonify({"ok": True, "can_edit": _can_edit(), "classes": showcase_dashboard(g.tenant)})
