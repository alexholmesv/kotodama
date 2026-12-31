"""Feature module: anonymous confessions.

Visitors submit short texts without signing in; an operator projects them and can hide any one.
First built for an art installation. All copy and pages live in the vessel's templates.
"""
from vessel_engine.modules.confessions.db import ensure_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.confessions.routes  # noqa: F401

MODULE_ID = 'confessions'
DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Create the confessions table (additive, idempotent)."""
    ensure_schema(tenant)
