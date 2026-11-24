"""Self check-in constants (Phase 18.7, decided 2026-11-24, Alex).

Students check themselves in to class with a 4-digit code the teacher shows on screen. It counts exactly like
a teacher marking them present (+1 point, trophies); a teacher or owner can always override it afterwards.
"""
MODULE_ID = "self_checkin"

# ASSUMPTIONS (classes store only a start time, no end time or timezone) -- change here if wrong.
TIMEZONE = "Asia/Tokyo"       # Improvazilla teaches in Tokyo
CLASS_MINUTES = 120           # no class end time is stored, so every class is assumed to last two hours

WINDOW_BEFORE_MINUTES = 15    # check-in opens this long before the class starts
WINDOW_AFTER_MINUTES = 15     # ...and closes this long after it ends
CODE_LENGTH = 4
MAX_WRONG_CODES = 5           # per student, per class day; then they must ask the teacher (4 digits are guessable)
