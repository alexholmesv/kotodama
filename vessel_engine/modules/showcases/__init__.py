"""Feature module: showcases.

Showcase units (a class's sessions grouped by date range, each with its own attendance
requirement), student eligibility, showcase sign-up and the streak/eligibility points.
Phase 16 in MASTER_PLAN.md; first built for Improvazilla (performing_arts_school archetype).
"""
from vessel_engine.modules.showcases.db import ensure_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.showcases.routes  # noqa: F401
import vessel_engine.modules.showcases.routes_showcase  # noqa: F401
import vessel_engine.modules.showcases.routes_dashboard  # noqa: F401

from vessel_engine.modules.showcases.config import MODULE_ID  # noqa: F401  (re-exported)

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the showcase tables and the classes.has_showcases column (additive, idempotent).

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    ensure_schema(tenant)
