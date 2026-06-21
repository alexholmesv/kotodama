"""Feature module: shifts.

Volunteer shift management system. Tracks shift assignments, student claims,
point awards, and shift response status (accepted/declined).
"""
from vessel_engine.modules.shifts.db import _ensure_shift_status_col, _ensure_bar_slots
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.shifts.routes  # noqa: F401

MODULE_ID = "shifts"

DEFAULT_CONFIG = {
    # Shift system config flags (currently no feature-level toggles, but
    # placeholder for future expansion: e.g., "default_points_per_shift", etc.)
}


def run_migrations(tenant):
    """Initialize shift system schema for this vessel.

    Creates the volunteer_shifts table if absent, runs additive migrations
    for backward compatibility with prior schema versions.

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    # Ensure all required columns exist in shifts table
    _ensure_shift_status_col(tenant)
    _ensure_bar_slots(tenant)
