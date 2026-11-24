"""Routes for the promotions module: staff maintain prizes and tickets, students draw a random prize.

Gated by @require_feature('promotions'). Stage managers and owners maintain; students (anyone with a
client record) see what their points can win, draw, and keep their tickets. Every change is POST.

Staff:
  - GET  /promotions                         — the maintainer page (Backstage)
  - GET  /api/promotions                      — every promotion (also hidden ones) + icon choices
  - POST /api/promotions/create | <id>/update | <id>/active | <id>/delete
  - GET  /api/promotions/redemptions          — who won what, newest first, with ticket code and used status
  - GET  /api/promotions/tickets/lookup?code= — find a ticket by the code a student shows
  - POST /api/promotions/tickets/<id>/used    — {used: bool}: mark a ticket used (or undo)
Student:
  - GET  /redeem-points                       — the page
  - GET  /api/my/prizes                       — balance, prizes in the draw, locked prizes, own tickets
  - POST /api/my/prizes/draw                  — spend points on a random prize; emails + inboxes the ticket
"""
from flask import g, jsonify, request

from database import fetch_one
from vessel_engine.auth import require_sm_access, require_vessel_auth
from vessel_engine.db import log_action
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules import require_feature
from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions import notify, redeem
from vessel_engine.modules.promotions.config import ICONS
from vessel_engine.modules.promotions.validation import PromotionError, PromotionNotFoundError
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor


# ── Helpers ──────────────────────────────────────────────────────────────────
def _ok(**extra):
    return jsonify({"ok": True, **extra})


def _failure(error: Exception):
    """404 for something missing, 400 for invalid input."""
    status = 404 if isinstance(error, PromotionNotFoundError) else 400
    return jsonify({"ok": False, "error": str(error)}), status


def _audit(action: str, detail: str) -> None:
    email, name, role = _actor()
    log_action(g.tenant, email, name, role, action, detail)


def _my_client_id() -> str:
    """The signed-in person's client id, or '' when they have no client record."""
    row = fetch_one(f"SELECT id FROM {_p(g.tenant)}_clients WHERE email = ?",
                    ((g.current_person or {}).get("email") or "",), db=_db(g.tenant))
    return (row or {}).get("id", "")


def _ticket(row: dict) -> dict:
    """A ticket as the browser needs it (no other student's contact details)."""
    return {"id": row["id"], "code": row["code"], "code_display": pdb.format_code(row["code"]),
            "title": row["title"], "badge": row["badge"], "icon": row["icon"], "cost": row["cost"],
            "created_at": row["created_at"], "used_at": row["used_at"], "student_name": row["student_name"]}


# ── Staff: the page ────────────────────────────────────────────
@vessel_bp.route("/promotions", methods=["GET"])
@require_sm_access
@require_feature("promotions")
def promotions_page():
    """The Stage Manager's Prize Shelf: stock the prizes, see who won what, check a ticket at the desk."""
    return render_vessel_template("promotions.html", active_page="promotions")


# ── Staff: prizes ────────────────────────────────────────────────────────────
@vessel_bp.route("/api/promotions", methods=["GET"])
@require_sm_access
@require_feature("promotions")
def api_promotions_list():
    return _ok(promotions=pdb.list_promotions(g.tenant), icons=list(ICONS))


@vessel_bp.route("/api/promotions/create", methods=["POST"])
@require_sm_access
@require_feature("promotions")
def api_promotions_create():
    body = request.get_json(silent=True) or {}
    try:
        promotion = pdb.create_promotion(
            g.tenant, body.get("title"), body.get("badge"), body.get("cost"),
            description=body.get("description", ""), icon=body.get("icon", "ticket"),
            limit_type=body.get("limit_type", "once"), stock=body.get("stock"))
    except PromotionError as error:
        return _failure(error)
    _audit("promotions.create", f"promotion={promotion['id']} title={promotion['title']}")
    return _ok(promotion=promotion)


@vessel_bp.route("/api/promotions/<promotion_id>/update", methods=["POST"])
@require_sm_access
@require_feature("promotions")
def api_promotions_update(promotion_id):
    body = request.get_json(silent=True) or {}
    try:
        promotion = pdb.update_promotion(g.tenant, promotion_id, **body)
    except PromotionError as error:
        return _failure(error)
    _audit("promotions.update", f"promotion={promotion_id} fields={','.join(sorted(body))}")
    return _ok(promotion=promotion)


@vessel_bp.route("/api/promotions/<promotion_id>/active", methods=["POST"])
@require_sm_access
@require_feature("promotions")
def api_promotions_active(promotion_id):
    active = (request.get_json(silent=True) or {}).get("active")
    if not isinstance(active, bool):
        return jsonify({"ok": False, "error": "'active' must be true or false."}), 400
    try:
        promotion = pdb.set_active(g.tenant, promotion_id, active)
    except PromotionError as error:
        return _failure(error)
    _audit("promotions.active", f"promotion={promotion_id} active={active}")
    return _ok(promotion=promotion)


@vessel_bp.route("/api/promotions/<promotion_id>/delete", methods=["POST"])
@require_sm_access
@require_feature("promotions")
def api_promotions_delete(promotion_id):
    try:
        pdb.delete_promotion(g.tenant, promotion_id)
    except PromotionError as error:
        return _failure(error)
    _audit("promotions.delete", f"promotion={promotion_id}")
    return _ok()


# ── Staff: tickets ───────────────────────────────────────────────────────────
@vessel_bp.route("/api/promotions/redemptions", methods=["GET"])
@require_sm_access
@require_feature("promotions")
def api_promotions_redemptions():
    rows = [{**row, "code_display": pdb.format_code(row["code"])} for row in pdb.list_redemptions(g.tenant)]
    return _ok(redemptions=rows)


@vessel_bp.route("/api/promotions/tickets/lookup", methods=["GET"])
@require_sm_access
@require_feature("promotions")
def api_promotions_ticket_lookup():
    try:
        row = pdb.get_redemption_by_code(g.tenant, request.args.get("code", ""))
    except PromotionError as error:
        return _failure(error)
    return _ok(ticket={**_ticket(row), "student_email": row["student_email"]})


@vessel_bp.route("/api/promotions/tickets/<ticket_id>/used", methods=["POST"])
@require_sm_access
@require_feature("promotions")
def api_promotions_ticket_used(ticket_id):
    used = (request.get_json(silent=True) or {}).get("used")
    if not isinstance(used, bool):
        return jsonify({"ok": False, "error": "'used' must be true or false."}), 400
    email = (g.current_person or {}).get("email", "")
    try:
        changed = pdb.set_used(g.tenant, ticket_id, used, by=email)
        row = pdb.get_redemption(g.tenant, ticket_id)
    except PromotionError as error:
        return _failure(error)
    if changed:
        _audit("promotions.ticket_used" if used else "promotions.ticket_unused", f"ticket={ticket_id}")
    return _ok(changed=changed, ticket=_ticket(row), used_by=row["used_by"])


# ── Student ──────────────────────────────────────────────────────────────────
@vessel_bp.route("/redeem-points", methods=["GET"])
@require_vessel_auth
@require_feature("promotions")
def redeem_points_page():
    """The student's Redeem points page (the draw, with the winner's ticket modal)."""
    return render_vessel_template("redeem_points.html")


@vessel_bp.route("/api/my/prizes", methods=["GET"])
@require_vessel_auth
@require_feature("promotions")
def api_my_prizes():
    """What the signed-in student's points can win now, what is still out of reach, and their tickets."""
    client_id = _my_client_id()
    if not client_id:
        return jsonify({"ok": False, "code": "no_student_record", "error": "No student record for this account."}), 404
    pool = redeem.prize_pool(g.tenant, client_id)
    tickets = [_ticket(row) for row in pdb.list_redemptions(g.tenant, limit=1000) if row["client_id"] == client_id]
    status = redeem.draw_status(g.tenant, client_id)
    return _ok(balance=pool["balance"], eligible=pool["eligible"], locked=pool["locked"], tickets=tickets,
               can_draw=status["can_draw"], next_draw_at=status["next_draw_at"])


@vessel_bp.route("/api/my/prizes/draw", methods=["POST"])
@require_vessel_auth
@require_feature("promotions")
def api_my_prizes_draw():
    """Draw one random prize the student can afford. They never choose; the ticket is emailed and inboxed."""
    client_id = _my_client_id()
    if not client_id:
        return jsonify({"ok": False, "code": "no_student_record", "error": "No student record for this account."}), 404
    try:
        result = redeem.redeem_random(g.tenant, client_id)
    except redeem.UnknownStudentError as error:
        return jsonify({"ok": False, "code": error.code, "error": str(error)}), 404
    except redeem.WeeklyLimitError as error:
        return jsonify({"ok": False, "code": error.code, "error": str(error), "next_draw_at": error.next_draw_at}), 429
    except redeem.NothingToWinError as error:
        return jsonify({"ok": False, "code": error.code, "error": str(error)}), 409
    except redeem.RedeemError as error:
        return jsonify({"ok": False, "code": error.code, "error": str(error)}), 400
    ticket = result["ticket"]
    _audit("promotions.draw", f"ticket={ticket['id']} promotion={result['promotion']['id']} cost={result['spent']}")
    notified = notify.notify_win(g.tenant, client_id, result["promotion"], result["balance"], ticket)
    return _ok(promotion=result["promotion"], spent=result["spent"], balance=result["balance"],
               ticket=_ticket(ticket), notified=notified)
