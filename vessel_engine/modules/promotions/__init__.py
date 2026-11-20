"""Feature module: promotions.

Staff-defined prizes (badge, icon, points cost, limits) that students win by spending
Yes-And points on a random draw from the prizes they can afford. Phase 17 in MASTER_PLAN.md;
first built for Improvazilla (performing_arts_school archetype).
"""
from vessel_engine.modules.promotions.db import ensure_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.promotions.routes  # noqa: F401
from vessel_engine.modules.promotions.config import MODULE_ID  # noqa: F401  (re-exported)

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the promotions and redemptions tables (additive, idempotent).

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    ensure_schema(tenant)
