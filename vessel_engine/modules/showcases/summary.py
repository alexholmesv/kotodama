"""Showcase block for the class summary / Attendance page: who is where in the unit of a given day."""
from flask import g

import vessel_engine.modules._registry as registry
from vessel_engine.modules.showcases.config import MODULE_ID
from vessel_engine.modules.showcases.db import find_unit_for_day, get_has_showcases
from vessel_engine.modules.showcases.overview import unit_overview
from vessel_engine.staff_roles import is_admin

STUDENT_KEYS = ("attended", "required", "to_go", "status", "overridden", "signed_up")


def _can_override() -> bool:
    """Owner or admin staff, and not while previewing a teacher/student view (same rule as finances)."""
    identity = g.current_identity or {}
    if identity.get("previewing"):
        return False
    original = getattr(g, "original_identity_type", identity.get("identity_type"))
    return is_admin(identity, original)


def class_showcase_summary(tenant: dict, class_id: str, day: str, today: str | None = None) -> dict | None:
    """The unit containing `day` with every student's numbers, or None when there is nothing to show.

    None when the module is off, no date was given, the class has showcases switched off, or the
    date is outside every unit. Returns:
        {unit: {id, name, start_date, end_date}, counts, can_override, students: {client_id: {...}}}
    """
    if not day or not registry.feature_enabled(tenant, MODULE_ID) or not get_has_showcases(tenant, class_id):
        return None
    unit = find_unit_for_day(tenant, class_id, day)
    if unit is None:
        return None
    view = unit_overview(tenant, unit["id"], today)
    return {"unit": {key: unit[key] for key in ("id", "name", "start_date", "end_date")},
            "counts": view["counts"], "can_override": _can_override(),
            "students": {s["client_id"]: {key: s[key] for key in STUDENT_KEYS} for s in view["students"]}}
