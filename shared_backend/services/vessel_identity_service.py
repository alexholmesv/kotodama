"""Rename a Vessel's display name and give it a new public address (2026-12-04).

Built for Improvazilla -> ImprovazApp: the slug, folder and database file keep their old
names; only what people see changes. `vessels.name` feeds page chrome, the Scrying Pool and
email "Sent by" lines. `vessels.custom_domain` is matched by resolve_tenant() in app.py, and
vessel_engine/canonical_host.py redirects the old <slug>.<BASE_DOMAIN> address to it.
"""
from database import open_platform_db


# ── Lookups ────────────────────────────────────────────────
def _get_vessel(db, slug: str) -> dict:
    """Return the vessel row for slug. Raises ValueError when it does not exist."""
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone()
    if row is None:
        raise ValueError(f"No vessel with slug '{slug}'.")
    return dict(row)


def find_domain_conflict(db, slug: str, domain: str) -> str | None:
    """Describe what already answers at `domain`, or None when only this vessel would.

    Checks other vessels (slug = first label, or the same custom domain) and Familiars
    (slug = first label, or the same custom domain), because resolve_tenant() and the
    Familiar resolver both match on either.
    """
    label = domain.split('.')[0]
    clash = db.execute(
        "SELECT vessel_slug FROM vessels WHERE vessel_slug != ? AND (vessel_slug = ? OR custom_domain = ?)",
        (slug, label, domain)).fetchone()
    if clash:
        return f"vessel '{clash[0]}'"
    clash = db.execute(
        "SELECT slug FROM familiars WHERE slug = ? OR custom_domain = ?", (label, domain)).fetchone()
    if clash:
        return f"Familiar '{clash[0]}'"
    return None


# ── Updates ────────────────────────────────────────────────
def set_vessel_identity(slug: str, name: str | None = None, custom_domain: str | None = None,
                        dry_run: bool = False) -> dict:
    """Set a vessel's display name and/or custom domain.

    Args:
        slug: the vessel's slug (unchanged by this call)
        name: new display name; None leaves it as it is
        custom_domain: full host, e.g. 'improvazapp.kotodamaapp.com'; None leaves it, '' clears it
        dry_run: report the change without writing it
    Returns:
        {'before': {name, custom_domain}, 'after': {name, custom_domain}}
    Raises:
        ValueError: unknown slug, blank name, or a domain another vessel or Familiar answers at
    """
    db = open_platform_db()
    try:
        vessel = _get_vessel(db, slug)
        before = {'name': vessel['name'], 'custom_domain': vessel.get('custom_domain') or ''}
        after = dict(before)
        if name is not None:
            if not name.strip():
                raise ValueError("Name cannot be blank.")
            after['name'] = name.strip()
        if custom_domain is not None:
            domain = custom_domain.strip().lower()
            conflict = domain and find_domain_conflict(db, slug, domain)
            if conflict:
                raise ValueError(f"'{domain}' is already used by {conflict}.")
            after['custom_domain'] = domain
        if not dry_run and after != before:
            db.execute(
                "UPDATE vessels SET name = ?, custom_domain = ?, updated_at = datetime('now') WHERE vessel_slug = ?",
                (after['name'], after['custom_domain'] or None, slug))
            db.commit()
        return {'before': before, 'after': after}
    finally:
        db.close()
