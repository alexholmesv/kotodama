"""Rules that change showcase state: sign up, withdraw, override.

Decided 2026-11-19 (Alex): only eligible students sign up (even while the date is TBA); they
may withdraw until the stage manager closes sign-ups; a manual override notifies the student
but gives no points.
"""

from vessel_engine.modules.showcases.db import get_has_showcases, get_unit
from vessel_engine.modules.showcases.eligibility import STATUS_ELIGIBLE
from vessel_engine.modules.showcases.notify import notify_eligible
from vessel_engine.modules.showcases.progress import student_unit_progress
from vessel_engine.modules.showcases.showcase_db import (
    add_signup, clear_override, get_showcase, list_override_ids, remove_signup, set_override)
from vessel_engine.modules.showcases.validation import ShowcaseNotFoundError, ShowcaseUnitError
from vessel_engine.vessel_clock import vessel_today

NOT_ELIGIBLE = "You are not eligible for this showcase yet."
CLOSED = "Sign-ups for this showcase are closed."
CLOSED_WITHDRAW = "Sign-ups are closed. Ask a stage manager if you cannot make it."


def _open_unit(tenant: dict, unit_id: str) -> dict:
    """The unit, when it exists and its class still has showcases switched on."""
    unit = get_unit(tenant, unit_id)
    if unit is None or not get_has_showcases(tenant, unit["class_id"]):
        raise ShowcaseNotFoundError("Showcase unit not found.")
    return unit


def is_eligible(tenant: dict, unit: dict, client_id: str, today: str | None = None) -> bool:
    """Eligible by attendance, or by a staff override."""
    if client_id in list_override_ids(tenant, unit["id"]):
        return True
    today = today or vessel_today(tenant).isoformat()
    progress = student_unit_progress(tenant, unit, client_id, today)
    return progress["total"] > 0 and progress["status"] == STATUS_ELIGIBLE


def sign_up(tenant: dict, unit_id: str, client_id: str, today: str | None = None) -> bool:
    """Sign a student up. True when newly signed up, False when they already were.

    Raises:
        ShowcaseUnitError: not eligible, or sign-ups are closed. ShowcaseNotFoundError: unknown unit.
    """
    unit = _open_unit(tenant, unit_id)
    if get_showcase(tenant, unit_id)["signups_closed"]:
        raise ShowcaseUnitError(CLOSED)
    if not is_eligible(tenant, unit, client_id, today):
        raise ShowcaseUnitError(NOT_ELIGIBLE)
    return add_signup(tenant, unit_id, client_id)


def withdraw(tenant: dict, unit_id: str, client_id: str) -> bool:
    """Withdraw a student until staff close sign-ups. False when they were not signed up."""
    _open_unit(tenant, unit_id)
    if get_showcase(tenant, unit_id)["signups_closed"]:
        raise ShowcaseUnitError(CLOSED_WITHDRAW)
    return remove_signup(tenant, unit_id, client_id)


def apply_override(tenant: dict, unit_id: str, client_id: str, enabled: bool, set_by: str,
                   today: str | None = None) -> bool:
    """Staff mark a student eligible (or take the override away). True when something changed.

    Setting one tells the student by inbox, unless attendance already made them eligible
    (they were told then). No points either way.
    """
    unit = _open_unit(tenant, unit_id)
    if not enabled:
        return clear_override(tenant, unit_id, client_id)
    already_eligible = is_eligible(tenant, unit, client_id, today)
    changed = set_override(tenant, unit_id, client_id, set_by)
    if changed and not already_eligible:
        notify_eligible(tenant, client_id, unit)
    return changed
