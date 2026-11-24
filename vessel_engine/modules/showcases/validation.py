"""Pure validation for showcase units (no database access, easy to unit-test).

A showcase unit is a date range of one class whose sessions count toward one showcase.
Every function raises ShowcaseUnitError with a message that is safe to show to the user.
"""
from datetime import date

# ── Constants ────────────────────────────────────────────────────────────────
THRESHOLD_PERCENT = "percent"        # value = % of the unit's sessions a student must attend
THRESHOLD_SESSIONS = "sessions"      # value = fixed number of sessions a student must attend
THRESHOLD_TYPES = (THRESHOLD_PERCENT, THRESHOLD_SESSIONS)
DEFAULT_THRESHOLD_TYPE = THRESHOLD_PERCENT
DEFAULT_THRESHOLD_VALUE = 70
MIN_THRESHOLD_VALUE = 1
MAX_PERCENT = 100
MAX_NAME_LENGTH = 80
MAX_VENUE_LENGTH = 120
MAX_NOTES_LENGTH = 1000
ISO_DATE_LENGTH = len("YYYY-MM-DD")


class ShowcaseUnitError(ValueError):
    """A showcase unit input is invalid or refers to something that does not exist."""


class ShowcaseNotFoundError(ShowcaseUnitError):
    """The class or unit asked about does not exist (routes answer 404, not 400)."""


# ── Fields ───────────────────────────────────────────────────────────────────
def clean_name(raw) -> str:
    """Return the trimmed unit name; reject blank or over-long names."""
    name = raw.strip() if isinstance(raw, str) else ""
    if not name:
        raise ShowcaseUnitError("Showcase unit name cannot be blank.")
    if len(name) > MAX_NAME_LENGTH:
        raise ShowcaseUnitError(f"Showcase unit name must be {MAX_NAME_LENGTH} characters or fewer.")
    return name


def clean_show_date(raw) -> str | None:
    """The showcase date, or None while it is still to be announced (blank counts as TBA)."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return parse_iso_date(raw, "Showcase date").isoformat()


def clean_venue(raw) -> str:
    """Trimmed venue; blank is allowed (not decided yet)."""
    text = raw.strip() if isinstance(raw, str) else ""
    if len(text) > MAX_VENUE_LENGTH:
        raise ShowcaseUnitError(f"Venue must be {MAX_VENUE_LENGTH} characters or fewer.")
    return text


def clean_notes(raw) -> str:
    """Trimmed notes for students; blank is allowed."""
    text = raw.strip() if isinstance(raw, str) else ""
    if len(text) > MAX_NOTES_LENGTH:
        raise ShowcaseUnitError(f"Notes must be {MAX_NOTES_LENGTH} characters or fewer.")
    return text


def parse_iso_date(raw, label: str) -> date:
    """Parse a strict YYYY-MM-DD string. `label` names the field in the error message."""
    text = raw.strip() if isinstance(raw, str) else ""
    if len(text) != ISO_DATE_LENGTH:
        raise ShowcaseUnitError(f"{label} must be a date (YYYY-MM-DD).")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ShowcaseUnitError(f"{label} must be a real date (YYYY-MM-DD).") from None


def clean_date_range(start_raw, end_raw) -> tuple[str, str]:
    """Validate a start/end pair (inclusive, a single day is allowed); return ISO strings."""
    start = parse_iso_date(start_raw, "Start date")
    end = parse_iso_date(end_raw, "End date")
    if end < start:
        raise ShowcaseUnitError("End date cannot be before the start date.")
    return start.isoformat(), end.isoformat()


def clean_threshold(threshold_type, threshold_value) -> tuple[str, int]:
    """Validate the attendance requirement; return (type, whole-number value).

    percent  -> 1..100
    sessions -> 1 or more
    """
    if threshold_type not in THRESHOLD_TYPES:
        raise ShowcaseUnitError("Requirement type must be 'percent' or 'sessions'.")
    value = _whole_number(threshold_value)
    if value < MIN_THRESHOLD_VALUE:
        raise ShowcaseUnitError("The attendance requirement must be at least 1.")
    if threshold_type == THRESHOLD_PERCENT and value > MAX_PERCENT:
        raise ShowcaseUnitError("A percentage requirement cannot be more than 100.")
    return threshold_type, value


def _whole_number(raw) -> int:
    """Accept 7, '7' or 7.0; reject booleans, fractions and non-numbers."""
    if isinstance(raw, bool):
        raise ShowcaseUnitError("The attendance requirement must be a whole number.")
    if isinstance(raw, float) and not raw.is_integer():
        raise ShowcaseUnitError("The attendance requirement must be a whole number.")
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ShowcaseUnitError("The attendance requirement must be a whole number.") from None


# ── Overlap ──────────────────────────────────────────────────────────────────
def find_overlap(units: list[dict], start: str, end: str, exclude_id: str | None = None) -> dict | None:
    """Return the first unit whose inclusive date range overlaps start..end, else None.

    ISO date strings compare correctly as text. A unit never overlaps itself (`exclude_id`).
    """
    for unit in units:
        if unit["id"] == exclude_id:
            continue
        if start <= unit["end_date"] and end >= unit["start_date"]:
            return unit
    return None
