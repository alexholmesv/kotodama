"""Pure validation for promotions (no database access, easy to unit-test).

Every function raises PromotionError with a message that is safe to show to the user.
"""
from vessel_engine.modules.promotions import config as cfg


class PromotionError(ValueError):
    """A promotion input is invalid, or the redemption cannot happen."""


class PromotionNotFoundError(PromotionError):
    """The promotion (or student) asked about does not exist (routes answer 404, not 400)."""


class RedemptionNotFoundError(PromotionNotFoundError):
    """No redemption (ticket) with that id or code."""


def _text(raw, label: str, max_length: int, required: bool) -> str:
    value = raw.strip() if isinstance(raw, str) else ""
    if required and not value:
        raise PromotionError(f"{label} cannot be blank.")
    if len(value) > max_length:
        raise PromotionError(f"{label} must be {max_length} characters or fewer.")
    return value


def clean_title(raw) -> str:
    return _text(raw, "Title", cfg.MAX_TITLE_LENGTH, required=True)


def clean_badge(raw) -> str:
    """The big headline on the card, e.g. '10% OFF' or 'BRING A FRIEND FREE'."""
    return _text(raw, "Card headline", cfg.MAX_BADGE_LENGTH, required=True)


def clean_description(raw) -> str:
    return _text(raw, "Description", cfg.MAX_DESCRIPTION_LENGTH, required=False)


def clean_icon(raw) -> str:
    icon = raw.strip().lower() if isinstance(raw, str) else cfg.DEFAULT_ICON
    if icon not in cfg.ICONS:
        raise PromotionError("Pick one of the available icons.")
    return icon


def _whole_number(raw, label: str, low: int, high: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise PromotionError(f"{label} must be a whole number.")
    try:
        number = int(raw)
    except ValueError:
        raise PromotionError(f"{label} must be a whole number.") from None
    if not low <= number <= high:
        raise PromotionError(f"{label} must be between {low} and {high}.")
    return number


def clean_cost(raw) -> int:
    return _whole_number(raw, "Points cost", cfg.MIN_COST, cfg.MAX_COST)


def clean_limit(raw) -> str:
    limit = raw.strip().lower() if isinstance(raw, str) else cfg.DEFAULT_LIMIT
    if limit not in cfg.LIMIT_TYPES:
        raise PromotionError("Limit must be 'once' or 'repeat'.")
    return limit


def clean_stock(raw):
    """None / blank = unlimited stock; otherwise a whole number of redemptions available."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return _whole_number(raw, "Stock", cfg.MIN_STOCK, cfg.MAX_STOCK)
