"""Feature module: challenges.

Challenge posting, accepting, response submission, peer rating, and winner
resolution system. Part of the BigYes theatrical improv platform.
"""
from vessel_engine.modules.challenges.db import _ensure_challenge_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.challenges.routes  # noqa: F401

MODULE_ID = "challenges"

DEFAULT_CONFIG = {
    "challenges_default_points": 20,
    "challenges_default_duration_hours": 48,
    "challenges_response_window_seconds": 30,
}


def run_migrations(tenant):
    """Initialize challenge system schema for this vessel.

    Creates four tables (challenges, acceptances, responses, ratings) and
    runs additive migrations to support backward compatibility.

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    _ensure_challenge_schema(tenant)
