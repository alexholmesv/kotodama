"""Data for the Showcases dashboard page: every active class with its units, counts and showcase details."""
from datetime import date

from vessel_engine.db.schedule import get_classes
from vessel_engine.modules.showcases.db import get_has_showcases, list_units
from vessel_engine.modules.showcases.overview import unit_overview, unit_phase

CLASS_FIELDS = ("id", "name", "instructor", "schedule_day", "schedule_time")


def _unit_card(tenant: dict, unit: dict, today: str) -> dict:
    """One unit with the numbers the dashboard row shows (no per-student detail)."""
    view = unit_overview(tenant, unit["id"], today)
    return {"id": unit["id"], "name": unit["name"], "start_date": unit["start_date"], "end_date": unit["end_date"],
            "phase": unit_phase(unit, today), "counts": view["counts"], "showcase": view["showcase"],
            "total_sessions": len(view["session_dates"])}


def showcase_dashboard(tenant: dict, today: str | None = None) -> list[dict]:
    """Active classes in schedule order; each has `has_showcases` and its `units` (earliest first)."""
    today = today or date.today().isoformat()
    cards = []
    for cls in get_classes(tenant):
        enabled = get_has_showcases(tenant, cls["id"])
        units = [_unit_card(tenant, u, today) for u in list_units(tenant, cls["id"])] if enabled else []
        cards.append({**{key: cls.get(key) for key in CLASS_FIELDS}, "has_showcases": enabled, "units": units})
    return cards
