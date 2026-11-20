"""Promotions constants, in one place (decided 2026-11-20, Alex).

Students spend Yes-And points ({p}_clients.points) to redeem a promotion that a Stage Manager
or owner defined. Lifetime points earned = the current balance + everything ever spent.
"""
MODULE_ID = "promotions"          # the feature flag / registry key

MAX_TITLE_LENGTH = 80
MAX_BADGE_LENGTH = 24             # the big headline on the card, e.g. "10% OFF"
MAX_DESCRIPTION_LENGTH = 300
MIN_COST = 1
MAX_COST = 100000
MIN_STOCK = 1
MAX_STOCK = 100000

LIMIT_ONCE = "once"               # a student can redeem it a single time
LIMIT_REPEAT = "repeat"           # a student can redeem it again and again
LIMIT_TYPES = (LIMIT_ONCE, LIMIT_REPEAT)
DEFAULT_LIMIT = LIMIT_ONCE

# Icon keys the maintainer's picker offers. The templates map each key to an emoji / glyph.
ICONS = ("ticket", "percent", "gift", "star", "friend", "drink", "mic", "heart", "bolt", "crown")
DEFAULT_ICON = "ticket"
