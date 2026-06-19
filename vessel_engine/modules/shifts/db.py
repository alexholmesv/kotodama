"""Database layer for Shifts feature.

All vessel-scoped DB queries for this module. Currently re-exports functions
from the main shifts DB module (vessel_engine/db/bigyes/shifts.py) during
the migration to modular architecture.
"""

# During Phase 5 migration, DB functions remain in vessel_engine.db.bigyes.shifts
# Re-export here for module-local imports
from vessel_engine.db.bigyes.shifts import (
    _ensure_shift_status_col,
    _ensure_bar_slots,
    get_shifts,
    assign_shift,
    respond_shift,
    get_student_shifts,
)

__all__ = [
    "_ensure_shift_status_col",
    "_ensure_bar_slots",
    "get_shifts",
    "assign_shift",
    "respond_shift",
    "get_student_shifts",
]
