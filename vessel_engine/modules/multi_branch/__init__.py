"""Feature module: multi_branch.

Several branches (DojoDesk: dojos) inside one vessel, with members linked to one or more
branches and managers assigned the branches they run. Phase 22.1 in MASTER_PLAN.md; first
built for DojoDesk (dojo archetype). Schema (22.1.1), access rules + switcher (22.1.2);
the owner screen comes in 22.1.3.
"""
from vessel_engine.modules.multi_branch.config import MODULE_ID  # noqa: F401  (re-exported)
from vessel_engine.modules.multi_branch.db import ensure_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.multi_branch.routes  # noqa: F401

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the branches, branch members and branch staff tables (additive, idempotent).

    Args:
        tenant: vessel dict (requires 'vessel_slug' and its prefix)
    """
    ensure_schema(tenant)
