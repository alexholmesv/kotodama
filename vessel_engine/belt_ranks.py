"""vessel_engine/belt_ranks.py — Grade (belt rank) list per vessel, read from Runes.

A vessel's ordered grade list lives in its Runes under ``belt_ranks``; vessels without
one get DEFAULT_BELT_RANKS (the generic coloured-belt list the dojo archetype has always
shown). Each rank names a ``belt`` colour key, never a hex value: the vessel's own
tokens.css turns the key into a colour (e.g. DojoDesk ``--dd-belt-<belt>``), so the
engine stays free of vessel styling.

Rank shape: {"id": "9kyu", "label": "9 Kyu", "kind": "kyu", "order": 1, "belt": "white"}
    id     unique, stored on promotions
    label  shown to people (translated in templates)
    kind   free grouping word (e.g. kyu / dan); optional
    order  ascending rank position; optional, list order is used when absent
    belt   colour key for the vessel's belt tokens
"""

from shared_backend.services.tenant_service import get_tenant_config

RUNES_KEY = 'belt_ranks'
REQUIRED_FIELDS = ('id', 'label', 'belt')

DEFAULT_BELT_RANKS = [
    {'id': name.lower(), 'label': name, 'order': position, 'belt': name.lower()}
    for position, name in enumerate(
        ['White', 'Yellow', 'Orange', 'Green', 'Blue', 'Purple', 'Brown', 'Red', 'Black'],
        start=1,
    )
]


def validate_belt_ranks(ranks) -> list[dict]:
    """Check a grade list and return it sorted by rank position.

    Args:
        ranks: list of rank dicts (see module docstring).

    Returns:
        list[dict]: copies of the ranks, sorted by ``order`` (list position when absent).

    Raises:
        ValueError: not a non-empty list, a rank misses a required field or has an
            empty one, or two ranks share an id.
    """
    if not isinstance(ranks, list) or not ranks:
        raise ValueError("belt_ranks must be a non-empty list")
    seen = set()
    checked = []
    for position, rank in enumerate(ranks, start=1):
        if not isinstance(rank, dict):
            raise ValueError(f"belt rank #{position} is not an object")
        missing = [f for f in REQUIRED_FIELDS if not str(rank.get(f) or '').strip()]
        if missing:
            raise ValueError(f"belt rank #{position} is missing {', '.join(missing)}")
        if rank['id'] in seen:
            raise ValueError(f"belt rank id '{rank['id']}' is used twice")
        seen.add(rank['id'])
        checked.append({**rank, 'order': rank.get('order', position)})
    return sorted(checked, key=lambda r: r['order'])


def get_belt_ranks(tenant: dict) -> list[dict]:
    """Return the vessel's grade list, lowest first.

    Args:
        tenant: vessel dict (needs 'runes' or 'config').

    Returns:
        list[dict]: ranks from Runes, or DEFAULT_BELT_RANKS when Runes have none.

    Raises:
        ValueError: the Runes hold a malformed list (written outside
            scripts/apply_vessel_runes.py, which validates first).
    """
    ranks = get_tenant_config(tenant).get(RUNES_KEY)
    if not ranks:
        return [dict(r) for r in DEFAULT_BELT_RANKS]
    return validate_belt_ranks(ranks)


def get_belt_rank(tenant: dict, rank_id: str) -> dict | None:
    """Return one rank by id, or None when the vessel has no such rank."""
    return next((r for r in get_belt_ranks(tenant) if r['id'] == rank_id), None)
