"""Familiar registration and lookup (FAMILIARS.md, MASTER_PLAN.md Phase 6.5).

A Familiar is not a Vessel — no runes, no arcana_tier, no module system, no tenant
database. This module deliberately mirrors the shape of tenant_service.py (the Vessel
equivalent) without sharing code with it, per AI_LAWS Law 10: the two concepts are kept
architecturally separate even though they now share one flat subdomain namespace.

Only the slug-uniqueness check is implemented here so far (6.5.1). Creation, health-check
updates, and edit/reshuffle support land in 6.5.4/6.5.7/6.5.11 — do not add them here
speculatively ahead of those microsteps.
"""
from database import open_platform_db


def is_slug_available(slug: str) -> bool:
    """Check whether a slug is free to use for a new Familiar.

    Vessels and Familiars share one flat subdomain namespace (`<slug>.kotodamaapp.com`
    for both, see FAMILIARS.md §1.1) — a slug already claimed by either must be rejected
    for the other. SQLite can't express a uniqueness constraint spanning two separate
    tables, so this check is enforced here in application code instead, and must be
    called before any INSERT into either `vessels` or `familiars`.

    Args:
        slug: candidate slug (already validated for character set/length by the caller —
            see the VALID_SLUG pattern in scripts/provision_new_instance.py)

    Returns:
        True if the slug exists in neither `vessels.vessel_slug` nor `familiars.slug`.
    """
    db = open_platform_db()
    try:
        vessel_row = db.execute(
            "SELECT 1 FROM vessels WHERE vessel_slug = ?", (slug,)
        ).fetchone()
        if vessel_row:
            return False

        familiar_row = db.execute(
            "SELECT 1 FROM familiars WHERE slug = ?", (slug,)
        ).fetchone()
        return familiar_row is None
    finally:
        db.close()
