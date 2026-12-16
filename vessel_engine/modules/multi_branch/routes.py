"""Routes for the multi_branch module: see my branches and switch the current one.

Gated by @require_feature('multi_branch'); any signed-in member may use them, and only
ever sees or picks branches access.py allows.
  - GET  /api/branches/mine  — visible branches, the current one, whether I run it
  - POST /branch/switch      — form or JSON {branch_id, next}: pick the current branch
"""
from flask import jsonify, redirect, request

from vessel_engine.auth import require_vessel_auth
from vessel_engine.modules import require_feature
from vessel_engine.modules.multi_branch import web
from vessel_engine.routes import vessel_bp

DEFAULT_NEXT = "/dashboard"
_PUBLIC_FIELDS = ("id", "name", "slug", "federation", "city", "watermark", "logo_path")


def _public(branch: dict | None) -> dict | None:
    return {key: branch[key] for key in _PUBLIC_FIELDS} if branch else None


def _safe_next(raw) -> str:
    """Only same-site paths ('/x'), never another host ('//x', 'http://x')."""
    value = raw if isinstance(raw, str) else ""
    return value if value.startswith("/") and not value.startswith("//") and "\\" not in value else DEFAULT_NEXT


@vessel_bp.route("/api/branches/mine", methods=["GET"])
@require_vessel_auth
@require_feature("multi_branch")
def my_branches():
    """The branches the signed-in person may see, and which one is current."""
    context = web.branch_context()
    return jsonify({"ok": True, "branches": [_public(b) for b in context["branches"]],
                    "current": _public(context["current"]),
                    "can_manage_current": context["can_manage_current"]})


@vessel_bp.route("/branch/switch", methods=["POST"])
@require_vessel_auth
@require_feature("multi_branch")
def switch_branch():
    """Make another allowed branch the current one; 403 for a branch the person may not see."""
    body = request.get_json(silent=True) or request.form
    chosen = web.choose_branch(str(body.get("branch_id") or ""))
    if not chosen:
        return jsonify({"ok": False, "error": "You cannot open that dojo."}), 403
    if request.is_json:
        return jsonify({"ok": True, "current": _public(chosen)})
    return redirect(_safe_next(body.get("next")))
