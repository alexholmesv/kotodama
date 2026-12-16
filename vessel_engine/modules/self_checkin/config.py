"""Self check-in constants (Phase 18.7, decided 2026-11-24, Alex).

Students check themselves in to class with an improv word the teacher shows on screen (4 digits until 2026-12-16). It counts exactly like
a teacher marking them present (+1 point, trophies); a teacher or owner can always override it afterwards.
"""
MODULE_ID = "self_checkin"

# ASSUMPTIONS (classes store only a start time, no end time or timezone) -- change here if wrong.
TIMEZONE = "Asia/Tokyo"       # ImprovazApp teaches in Tokyo
CLASS_MINUTES = 120           # no class end time is stored, so every class is assumed to last two hours

WINDOW_BEFORE_MINUTES = 15    # check-in opens this long before the class starts
WINDOW_AFTER_MINUTES = 15     # ...and closes this long after it ends
STAFF_PREVIEW_MINUTES = 60    # teachers / stage managers see the code on their dashboard this long before the class starts
NO_REPEAT_DAYS = 182          # the code is an improv word (words.py); a word is not reused within ~6 months, school-wide
MAX_WRONG_CODES = 5           # per student, per class day; then they must ask the teacher
