"""vessel_engine/dojo_dashboard.py — data for a dojo-archetype dashboard (Phase 22, 2026-12-16).

Feeds the DojoDesk dashboard, a faithful port of the original app's shared/dashboard.html:
the signed-in person's card and current grade, and for staff the belt distribution of the
current dojo. Grades come from the vessel's rank list in the Runes (belt_ranks), counted from
each member's latest belt promotion. Cards whose features are not built yet (events, news,
finances, passport) get empty lists and show the original empty states.
"""
from flask import g

from database import fetch_all
from vessel_engine.belt_ranks import get_belt_ranks
from vessel_engine.db._helpers import _db, _p
from vessel_engine.staff_roles import is_admin

NO_GRADE = {"id": "", "label": "", "kind": "", "order": 0, "belt": "none"}


def _latest_promotions(tenant: dict) -> dict:
    """client_id → latest promotion row (to_belt, promoted_at, instructor)."""
    p = _p(tenant)
    try:
        rows = fetch_all(
            f"SELECT client_id, to_belt, promoted_at, instructor FROM {p}_belt_promotions "
            f"ORDER BY promoted_at, rowid", db=_db(tenant))
    except Exception:   # vessel without the belt table: nobody has a grade yet
        return {}
    return {r["client_id"]: r for r in rows}   # oldest first, so the newest promotion wins


def _grade(rank: dict | None, promo: dict | None) -> dict | None:
    """The grade card data for one member, or None when they have no grade."""
    if not rank or not promo:
        return None
    dan = int(rank["id"].replace("dan", "")) if rank["kind"] == "dan" and rank["id"].endswith("dan") else 0
    return {"id": rank["id"], "label": rank["label"], "belt": rank["belt"], "is_dan": rank["kind"] == "dan",
            "dan_num": dan, "awarded_at": (promo.get("promoted_at") or "")[:10], "awarded_by": promo.get("instructor") or ""}


def _members_in_scope(tenant: dict, branch: dict | None) -> list[dict]:
    """Active members of the current dojo (or of the whole vessel when there are no dojos)."""
    p = _p(tenant)
    if branch:
        from vessel_engine.modules.multi_branch import membership as m
        return [c for c in m.clients_of(tenant, m.MEMBERS, branch["id"]) if c.get("is_active")]
    return fetch_all(f"SELECT id FROM {p}_clients WHERE is_active = 1 AND deleted_at IS NULL", db=_db(tenant))


def belt_distribution(tenant: dict, branch: dict | None) -> list[dict]:
    """One row per grade (lowest first) with its member count; a "no grade" row when any member has none."""
    ranks = get_belt_ranks(tenant)
    latest = _latest_promotions(tenant)
    counts = {r["id"]: 0 for r in ranks}
    ungraded = 0
    for member in _members_in_scope(tenant, branch):
        to_belt = (latest.get(member["id"]) or {}).get("to_belt")
        if to_belt in counts:
            counts[to_belt] += 1
        else:
            ungraded += 1
    rows = [{"code": r["id"], "label": r["label"], "belt": r["belt"], "count": counts[r["id"]]} for r in ranks]
    if ungraded:
        rows.insert(0, {"code": "", "label": None, "belt": "none", "count": ungraded})
    return rows


def current_grades(tenant: dict) -> dict:
    """client_id → current grade (see _grade), or None when the stored belt is not in the rank list."""
    ranks = {r["id"]: r for r in get_belt_ranks(tenant)}
    return {cid: _grade(ranks.get(promo["to_belt"]), promo) for cid, promo in _latest_promotions(tenant).items()}


def member_grade(tenant: dict, client_id: str) -> dict | None:
    """The member's current grade (see _grade), or None."""
    return current_grades(tenant).get(client_id) if client_id else None


def viewer_role() -> tuple[str, bool]:
    """(role name for the badge, is staff) for the signed-in person."""
    identity = getattr(g, "current_identity", None) or {}
    staff = is_admin(identity, getattr(g, "original_identity_type", None))
    return ("owner" if identity.get("is_owner") else (identity.get("identity_type") or "student")), staff


def dashboard_context(tenant: dict, branch: dict | None, client_id: str) -> dict:
    """Everything the dojo dashboard template reads."""
    from vessel_engine.dojo_members import runs_current_dojo
    runs_dojo = runs_current_dojo()
    role, staff = viewer_role()
    return {
        "dd_role": role,
        "dd_is_staff": staff,
        "dd_grade": member_grade(tenant, client_id),
        "dd_runs_dojo": runs_dojo,
        "belt_distribution": belt_distribution(tenant, branch) if runs_dojo else [],
        "student_finance": None,      # 22.6 monthly fees
        "finance_data": None,         # 22.6 finances
        "passport_regs": [],          # 22.5 events (attended)
        "upcoming_events": [],        # 22.5 events with RSVP
        "rsvp_map": {},
        "news_posts": [],             # 22.4 news
        "active_page": "dashboard",
    }


def render_dashboard():
    """Render the dojo dashboard for the signed-in person (current dojo when the vessel has several)."""
    from vessel_engine.modules import feature_enabled
    from vessel_engine.renderer import render_vessel_template
    branch, client_id = None, ""
    if feature_enabled(g.tenant, "multi_branch"):
        from vessel_engine.modules.multi_branch import web
        branch, client_id = web.current_branch(), web.my_client_id()
    return render_vessel_template("dashboard.html", **dashboard_context(g.tenant, branch, client_id))
