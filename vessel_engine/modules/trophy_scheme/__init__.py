"""Feature module: trophy_scheme.

The points-bearing trophy catalog for the performing-arts archetype (Improvazilla): open trophies
for classes, streaks, Iron Attendance, showcases and challenges, each awarded once with points.
Phase 18 in MASTER_PLAN.md. When enabled it replaces the classic BigYes trophy loop for that vessel.
"""
from vessel_engine.modules.trophy_scheme.config import MODULE_ID  # noqa: F401  (re-exported)

# Import routes to trigger @vessel_bp.route decorators (the student Trophies endpoint)
import vessel_engine.modules.trophy_scheme.routes  # noqa: F401

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the scheme's tables and take the one-time baseline (additive, idempotent).

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    from vessel_engine.modules.trophy_scheme.db import ensure_baseline
    from vessel_engine.modules.trophy_scheme.exclusive import ensure_exclusive_schema
    ensure_baseline(tenant)
    ensure_exclusive_schema(tenant)
