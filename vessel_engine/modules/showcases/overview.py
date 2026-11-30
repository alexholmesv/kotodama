"""What staff and students see about a unit: progress with overrides and sign-ups applied.

Reads only; the rules that change things (sign up, withdraw, override) are in signup_service.py.
"""

from database import fetch_all
from vessel_engine.db.attendance_state import ensure_attendance_schema
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.showcases.db import get_has_showcases, get_unit, list_units
from vessel_engine.modules.showcases.eligibility import STATUS_ELIGIBLE
from vessel_engine.modules.showcases.progress import student_unit_progress, unit_progress
from vessel_engine.modules.showcases.showcase_db import (
    total_award_points,
    get_showcase, is_signed_up, list_override_ids, list_signups)
from vessel_engine.modules.showcases.validation import ShowcaseNotFoundError
from vessel_engine.vessel_clock import vessel_today

PHASE_UPCOMING, PHASE_CURRENT, PHASE_PAST = "upcoming", "current", "past"
STATUS_KEYS = ("eligible", "can_qualify", "cannot_qualify")


def unit_phase(unit: dict, today: str) -> str:
    """Where the unit's date range is relative to today."""
    if today < unit["start_date"]:
        return PHASE_UPCOMING
    return PHASE_PAST if today > unit["end_date"] else PHASE_CURRENT


def unit_overview(tenant: dict, unit_id: str, today: str | None = None) -> dict:
    """Everything the staff views need about one unit.

    Returns:
        {unit, showcase, session_dates, signups, counts, students}; each student has the
        progress numbers plus `overridden`, `signed_up` and `status` (eligible when overridden).
    Raises:
        ShowcaseNotFoundError: unknown unit.
    """
    today = today or vessel_today(tenant).isoformat()
    if get_unit(tenant, unit_id) is None:
        raise ShowcaseNotFoundError("Showcase unit not found.")
    base = unit_progress(tenant, unit_id, today)
    overridden = list_override_ids(tenant, unit_id)
    signups = list_signups(tenant, unit_id)
    signed = {s["client_id"] for s in signups}
    students = [{**s, "overridden": s["client_id"] in overridden, "signed_up": s["client_id"] in signed,
                 "status": STATUS_ELIGIBLE if s["client_id"] in overridden else s["status"]}
                for s in base["students"]]
    counts = {key: sum(1 for s in students if s["status"] == key) for key in STATUS_KEYS}
    counts["signed_up"] = len(signups)
    return {"unit": base["unit"], "showcase": get_showcase(tenant, unit_id),
            "session_dates": base["session_dates"], "signups": signups, "counts": counts,
            "students": students}


def _my_classes(tenant: dict, client_id: str) -> list[dict]:
    """Classes the student is enrolled in or has attended as a walk-in: {id, name, enrolled}, by name."""
    ensure_attendance_schema(tenant)
    p = _p(tenant)
    return fetch_all(
        f"SELECT * FROM (SELECT c.id, c.name, EXISTS(SELECT 1 FROM {p}_enrollments e WHERE e.class_id = c.id "
        f"AND e.client_id = ?) AS enrolled, EXISTS(SELECT 1 FROM {p}_attendance a WHERE a.class_id = c.id "
        f"AND a.client_id = ? AND a.notes IN ('present', 'late')) AS walked_in FROM {p}_classes c) "
        f"WHERE enrolled OR walked_in ORDER BY name", (client_id, client_id), db=_db(tenant))


def my_showcases(tenant: dict, client_id: str, today: str | None = None) -> list[dict]:
    """The student's showcase cards: one per unit of every class with showcases that they are
    enrolled in (walk-ins: only the units they attended), earliest first.

    Each card: {class_id, class_name, unit, phase, showcase, progress, overridden, status,
    signed_up, can_sign_up}. `can_sign_up` is True when eligible, not signed up, sign-ups open.
    """
    today = today or vessel_today(tenant).isoformat()
    p = _p(tenant)
    cards = []
    for cls in _my_classes(tenant, client_id):
        if not get_has_showcases(tenant, cls["id"]):
            continue
        for unit in list_units(tenant, cls["id"]):
            progress = student_unit_progress(tenant, unit, client_id, today)
            if not cls["enrolled"] and not progress["attended"]:
                continue  # a walk-in only follows the units they actually turned up to
            overridden = client_id in list_override_ids(tenant, unit["id"])
            status = STATUS_ELIGIBLE if overridden else progress["status"]
            showcase = get_showcase(tenant, unit["id"])
            signed_up = is_signed_up(tenant, unit["id"], client_id)
            cards.append({
                "class_id": cls["id"], "class_name": cls["name"], "unit": unit,
                "phase": unit_phase(unit, today), "showcase": showcase, "progress": progress,
                "overridden": overridden, "status": status, "signed_up": signed_up,
                "can_sign_up": status == STATUS_ELIGIBLE and not signed_up and not showcase["signups_closed"]})
    return sorted(cards, key=lambda c: (c["unit"]["start_date"], c["class_name"]))


def my_showcase_overview(tenant: dict, client_id: str, today: str | None = None) -> dict:
    """Everything the student dashboard section needs.

    Returns:
        {enabled, cards, summary: {attended, signed_up, points}, past: [{unit_name, class_name, show_date, venue}]}
        `enabled` is False when none of the student's classes has showcases on (the section stays hidden).
        A showcase counts as attended when the student signed up and its date is today or earlier (decided 2026-11-19).
    """
    today = today or vessel_today(tenant).isoformat()
    p = _p(tenant)
    enabled = any(get_has_showcases(tenant, c["id"]) for c in _my_classes(tenant, client_id))
    cards = my_showcases(tenant, client_id, today) if enabled else []

    def happened(card):
        return bool(card["signed_up"] and card["showcase"]["show_date"] and card["showcase"]["show_date"] <= today)

    past = [{"unit_name": c["unit"]["name"], "class_name": c["class_name"],
             "show_date": c["showcase"]["show_date"], "venue": c["showcase"]["venue"]}
            for c in sorted(cards, key=lambda c: c["showcase"]["show_date"] or "", reverse=True) if happened(c)]
    summary = {"attended": len(past), "signed_up": sum(1 for c in cards if c["signed_up"] and not happened(c)),
               "points": total_award_points(tenant, client_id) if enabled else 0}
    return {"enabled": enabled, "cards": cards, "summary": summary, "past": past}
