"""What day it is at the school (19.13, 2026-11-30, Claude).

The server clock is not the school's clock. A vessel's day follows the `timezone` entry in its Runes;
without one, a vessel with self check-in uses that module's time zone (check-in already runs on it).
Any other vessel keeps the server date, as before.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from shared_backend.services.tenant_service import get_tenant_config


def vessel_timezone(tenant: dict) -> str | None:
    config = get_tenant_config(tenant) or {}
    if config.get("timezone"):
        return config["timezone"]
    if (config.get("features") or {}).get("self_checkin"):
        from vessel_engine.modules.self_checkin.config import TIMEZONE
        return TIMEZONE
    return None


def vessel_today(tenant: dict, now: datetime | None = None) -> date:
    """Today's date at the school. `now` (timezone-aware) is for tests."""
    zone = vessel_timezone(tenant)
    if not zone:
        return now.date() if now else date.today()
    return now.astimezone(ZoneInfo(zone)).date() if now else datetime.now(ZoneInfo(zone)).date()
