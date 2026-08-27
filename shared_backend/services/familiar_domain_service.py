"""Custom-domain lookup and validation for Familiars (2026-08-26 addition).

Split out from familiar_service.py to keep that file under AI_LAWS Law 2's 400-line
limit (it hit 448 with these two functions inline) — same reasoning
familiar_edit_service.py was already split out for: a cohesive, separable concern
deserves its own file rather than one file accumulating every Familiar-adjacent
function. See FAMILIARS.md §1.7 and MASTER_PLAN.md 6.5.16 for the full design context.
"""
from database import open_platform_db


def is_custom_domain_available(custom_domain: str, exclude_familiar_slug: str = None) -> bool:
    """Check whether a custom domain is free to attach to a Familiar.

    Mirrors is_slug_available()'s (familiar_service.py) reasoning exactly, extended to
    `custom_domain`: `resolve_tenant()` in app.py already matches Vessels by
    `vessel_slug = ? OR custom_domain = ?`, and resolve_and_serve_familiar() (via
    get_familiar_by_host() below) does the equivalent for Familiars — if the same domain
    string were ever stored on both a Vessel and a Familiar, resolve_tenant() runs first
    and the Familiar would silently become unreachable at that host with no error
    surfaced anywhere. Unlike `slug`, Vessels' own custom_domain is NOT currently
    uniqueness-checked anywhere in tenant_service.py — flagging that gap here rather than
    silently working around it (AI_LAWS "flag the discrepancy rather than silently
    picking one"); it means a pre-existing Vessel could theoretically already collide
    with a new Familiar's domain, and this check would not have prevented that
    pre-existing Vessel row from being created. It does prevent this codebase from ever
    making the problem worse going forward.

    Args:
        custom_domain: candidate domain, e.g. "www.masterkoldo.com" (exact string,
            matched later against the raw Host header — no www/apex normalization)
        exclude_familiar_slug: when editing an existing Familiar, its own slug — so a
            Familiar keeping its own already-assigned domain doesn't collide with itself

    Returns:
        True if custom_domain is not set on any Vessel, and not set on any other Familiar.
    """
    db = open_platform_db()
    try:
        vessel_row = db.execute(
            "SELECT 1 FROM vessels WHERE custom_domain = ?", (custom_domain,)
        ).fetchone()
        if vessel_row:
            return False

        if exclude_familiar_slug:
            familiar_row = db.execute(
                "SELECT 1 FROM familiars WHERE custom_domain = ? AND slug != ?",
                (custom_domain, exclude_familiar_slug)
            ).fetchone()
        else:
            familiar_row = db.execute(
                "SELECT 1 FROM familiars WHERE custom_domain = ?", (custom_domain,)
            ).fetchone()
        return familiar_row is None
    finally:
        db.close()


def get_familiar_by_host(host: str) -> dict | None:
    """Look up a single Familiar by request Host header — subdomain slug OR custom domain.

    Used only by vessel_engine/familiars_bp.py's resolve_and_serve_familiar() — every
    other caller in this codebase (admin edit/upload/delete/etc. routes) wants slug-only
    matching and should keep calling familiar_service.get_familiar_by_slug() instead, not
    this function, since a slug URL param is never a full Host header.

    Mirrors resolve_tenant()'s Vessel lookup in app.py exactly:
    `WHERE (vessel_slug = ? OR custom_domain = ?)`, first param the subdomain label,
    second the full host. custom_domain matching is an exact string compare against the
    raw host — no www/apex normalization (see is_custom_domain_available()'s docstring).

    Args:
        host: request.host with any ":<port>" already stripped, e.g. "abraxas.kotodamaapp.com"
            or "www.masterkoldo.com"

    Returns:
        familiars row dict, or None if host matches neither a slug nor a custom_domain
    """
    slug = host.split('.')[0]
    db = open_platform_db()
    try:
        row = db.execute(
            "SELECT * FROM familiars WHERE slug = ? OR custom_domain = ?",
            (slug, host)
        ).fetchone()
        return dict(row) if row else None
    finally:
        db.close()
