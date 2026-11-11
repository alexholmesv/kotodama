"""Feature module: class_tracker.

Teacher session notes (went well / went wrong / activities), per-student
notes, and a student self-evaluation questionnaire delivered after each
attended session. Part of the BigYes theatrical improv platform; see
areas/class-tracker-feature.md in project memory for the full design doc.
"""
from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.class_tracker.routes  # noqa: F401
import vessel_engine.modules.class_tracker.routes_notes  # noqa: F401

MODULE_ID = "class_tracker"

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Initialize class-tracker schema for this vessel.

    Creates four tables (class_sessions, session_notes, student_notes,
    self_eval_responses) via additive CREATE TABLE IF NOT EXISTS.

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    _ensure_class_tracker_schema(tenant)
