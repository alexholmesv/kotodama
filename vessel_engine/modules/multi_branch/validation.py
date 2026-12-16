"""Pure validation for branches (no database access, easy to unit-test).

Every function raises BranchError with a message that is safe to show to the user.
"""
import re
import unicodedata

from vessel_engine.modules.multi_branch import config as cfg


class BranchError(ValueError):
    """A branch input is invalid, or the change is not allowed."""


class BranchNotFoundError(BranchError):
    """The branch (or member) asked about does not exist (routes answer 404, not 400)."""


def _text(raw, label: str, max_length: int, required: bool) -> str:
    value = raw.strip() if isinstance(raw, str) else ""
    if required and not value:
        raise BranchError(f"{label} cannot be blank.")
    if len(value) > max_length:
        raise BranchError(f"{label} must be {max_length} characters or fewer.")
    return value


def clean_name(raw) -> str:
    return _text(raw, "Name", cfg.MAX_NAME_LENGTH, required=True)


def clean_federation(raw) -> str:
    return _text(raw, "Federation", cfg.MAX_TEXT_LENGTH, required=False)


def clean_city(raw) -> str:
    return _text(raw, "City", cfg.MAX_TEXT_LENGTH, required=False)


def clean_watermark(raw) -> str:
    """Short vertical watermark text (kanji); blank means the vessel default."""
    return _text(raw, "Watermark", cfg.MAX_WATERMARK_LENGTH, required=False)


def clean_logo_path(raw) -> str:
    return _text(raw, "Logo", cfg.MAX_LOGO_PATH_LENGTH, required=False)


def slug_from_name(name: str) -> str:
    """'Ranai Dojo – Karate' -> 'ranai-dojo-karate'. Blank when nothing Latin is left."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:cfg.MAX_SLUG_LENGTH].strip("-")


def clean_slug(raw, name: str) -> str:
    """Use the given slug, or derive one from the name. Raises BranchError when invalid."""
    value = raw.strip().lower() if isinstance(raw, str) and raw.strip() else slug_from_name(name)
    if not value:
        raise BranchError("Add a short web name (letters, numbers and dashes).")
    if len(value) > cfg.MAX_SLUG_LENGTH or not re.match(cfg.SLUG_PATTERN, value):
        raise BranchError("Web name may use only lowercase letters, numbers and single dashes.")
    return value
