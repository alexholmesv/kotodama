"""Feature module: self_checkin.

Students check themselves in to class with a teacher-shown 4-digit code, inside a window around the class
(Phase 18.7, MASTER_PLAN.md). Counts exactly like a teacher marking them present; staff can always override.
"""
from vessel_engine.modules.self_checkin.config import MODULE_ID  # noqa: F401  (re-exported)

import vessel_engine.modules.self_checkin.routes  # noqa: F401  (registers the @vessel_bp.route endpoints)

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the check-in tables (additive, idempotent)."""
    from vessel_engine.modules.self_checkin.db import ensure_schema
    ensure_schema(tenant)
