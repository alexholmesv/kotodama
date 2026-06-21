"""Database layer for Trophies feature.

All vessel-scoped DB queries for this module. Currently re-exports functions
from the main trophies DB module (vessel_engine/db/bigyes/trophies.py) during
the migration to modular architecture.
"""

# During Phase 5 migration, DB functions remain in vessel_engine.db.bigyes.trophies
# Re-export here for module-local imports
from vessel_engine.db.bigyes.trophies import (
    _ensure_trophy_schema,
    _check_perfect_attendance,
    _check_and_award_trophies,
    get_student_trophies,
    get_all_trophies,
)

__all__ = [
    "_ensure_trophy_schema",
    "_check_perfect_attendance",
    "_check_and_award_trophies",
    "get_student_trophies",
    "get_all_trophies",
]
