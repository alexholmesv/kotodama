"""Showcase awards after a roll-call mark: streak and eligibility points, eligible notice.

Everything here is idempotent: awards are keyed on (unit, student, kind), so re-marking a
student, or marking the same session twice, never pays twice or notifies twice.
"""
import vessel_engine.modules._registry as registry
from vessel_engine.modules.showcases.config import (
    AWARD_ELIGIBLE, AWARD_POINTS, AWARD_STREAK, STREAK_LENGTH)
from vessel_engine.modules.showcases.db import find_unit_for_day, get_has_showcases
from vessel_engine.modules.showcases.eligibility import STATUS_ELIGIBLE
from vessel_engine.modules.showcases.notify import notify_eligible
from vessel_engine.modules.showcases.progress import student_unit_progress
from vessel_engine.modules.showcases.showcase_db import grant_award, list_override_ids


def process_roll_call(tenant: dict, client_id: str, class_id: str, day: str,
                      today: str | None = None) -> dict:
    """Give the awards a student has earned in the unit that contains `day`.

    Returns:
        {"streak": bool, "eligible": bool, "notified": bool}: what was newly granted now.
        All False when the class has no showcases or `day` is outside every unit.
    """
    nothing = {"streak": False, "eligible": False, "notified": False}
    if not get_has_showcases(tenant, class_id):
        return nothing
    unit = find_unit_for_day(tenant, class_id, day)
    if unit is None:
        return nothing
    progress = student_unit_progress(tenant, unit, client_id, today)
    # Alex 2026-11-20: the Showcase Trio trophy (10 points) replaces the old +5 streak award, so when the
    # trophy scheme is on the streak award is still recorded (it triggers the trophy) but pays nothing.
    streak_points = 0 if registry.feature_enabled(tenant, "trophy_scheme") else AWARD_POINTS[AWARD_STREAK]
    streak = progress["streak"] >= STREAK_LENGTH and grant_award(
        tenant, unit["id"], client_id, AWARD_STREAK, streak_points)
    eligible = progress["total"] > 0 and progress["status"] == STATUS_ELIGIBLE and grant_award(
        tenant, unit["id"], client_id, AWARD_ELIGIBLE, AWARD_POINTS[AWARD_ELIGIBLE])
    # A student staff already overrode was told then; do not tell them twice.
    notified = eligible and client_id not in list_override_ids(tenant, unit["id"]) \
        and notify_eligible(tenant, client_id, unit)
    return {"streak": streak, "eligible": eligible, "notified": notified}
