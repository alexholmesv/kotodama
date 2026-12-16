"""Feature module: multi_branch.

Several branches (DojoDesk: dojos) inside one vessel, with members linked to one or more
branches and managers assigned the branches they run. Phase 22.1 in MASTER_PLAN.md; first
built for DojoDesk (dojo archetype). Schema and data only so far (22.1.1); access rules and
the switcher come in 22.1.2, the owner screen in 22.1.3.
"""
from vessel_engine.modules.multi_branch.config import MODULE_ID  # noqa: F401  (re-exported)
from vessel_engine.modules.multi_branch.db import ensure_schema

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the branches, branch members and branch staff tables (additive, idempotent).

    Args:
        tenant: vessel dict (requires 'vessel_slug' and its prefix)
    """
    ensure_schema(tenant)
