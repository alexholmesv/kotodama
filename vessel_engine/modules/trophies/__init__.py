"""Feature module: trophies.

Trophy/achievement system. Tracks student accomplishments and awards visual
recognition when award criteria are met.
"""
from vessel_engine.modules.trophies.db import _ensure_trophy_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.trophies.routes  # noqa: F401

MODULE_ID = "trophies"

DEFAULT_CONFIG = {
    # Trophy system config flags (currently no feature-level toggles, but
    # placeholder for future expansion: e.g., "award_minimum_points", etc.)
}


def run_migrations(tenant):
    """Initialize trophy system schema for this vessel.

    Creates the trophy definitions and student awards tables if absent,
    runs additive migrations for backward compatibility.

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    _ensure_trophy_schema(tenant)
