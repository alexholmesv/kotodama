"""vessel_engine/db/profile_points.py — which points total the Profile page shows (2026-11-20)."""


def profile_points(client: dict | None, identity: dict | None) -> int:
    """Points total for the Profile page.

    The live total is `{p}_clients.points`: attendance, challenge wins and showcase awards all credit it.
    `identities.points` is a legacy seeded value that nothing writes at runtime, so it is only a fallback
    for a student whose live total is still zero.
    """
    live = int((client or {}).get("points") or 0)
    if live:
        return live
    return int((identity or {}).get("points") or 0)
