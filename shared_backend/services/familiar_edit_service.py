"""Post-creation Familiar editing: uploads, renames, and reshuffling.

FAMILIARS.md §1.5/§4, MASTER_PLAN.md 6.5.6/6.5.7. Split out from familiar_service.py
(which owns creation + registry lookup) to keep both files under AI_LAWS Law 2's
400-line limit, and because "create a Familiar" and "edit/upload to an existing one"
are different enough concerns to warrant separate files.
"""
import os
from datetime import datetime

from werkzeug.utils import secure_filename

from database import open_platform_db
from vessel_engine.familiars.naming import generate_familiar_name
from vessel_engine.familiars.avatar import generate_avatar
from shared_backend.services.familiar_service import get_familiar_by_slug
from shared_backend.services.familiar_domain_service import is_custom_domain_available

# Baseline upload hygiene (FAMILIARS.md §1.5) — an allowlist, not "active scanning" of
# content (explicitly declined). No server-executable extension is ever accepted here,
# regardless of future edits to this set — Flask never executes anything under
# familiars/ server-side (FAMILIARS.md §1.1, zero-exception rule).
ALLOWED_UPLOAD_EXTENSIONS = {
    '.html', '.htm', '.css', '.js', '.json', '.png', '.jpg', '.jpeg', '.gif',
    '.svg', '.webp', '.woff', '.woff2', '.ttf', '.ico', '.txt',
}


def save_uploaded_file(slug: str, filename: str, file_storage) -> str:
    """Validate and save an uploaded file into a Familiar's own folder.

    Two layers of defense (FAMILIARS.md §1.5): werkzeug's secure_filename() strips path
    components and dangerous characters, then the resolved destination is independently
    confirmed to still be inside the Familiar's own folder before saving — belt-and-
    suspenders, since this endpoint is the one place user-controlled paths reach disk.

    Args:
        slug: target Familiar's slug
        filename: the uploaded file's original filename (untrusted)
        file_storage: a werkzeug FileStorage (e.g. from request.files['file'])

    Returns:
        The absolute path the file was saved to

    Raises:
        ValueError: unknown slug, disallowed extension, empty filename after
            sanitization, or a resolved path that escapes the Familiar's own folder
    """
    familiar = get_familiar_by_slug(slug)
    if not familiar:
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    safe_name = secure_filename(filename)
    if not safe_name:
        raise ValueError("Invalid filename.")

    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(
            f"File type '{ext}' is not allowed. Allowed: "
            f"{', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}"
        )

    folder_real = os.path.realpath(familiar['folder_path'])
    destination = os.path.realpath(os.path.join(folder_real, safe_name))
    if destination != folder_real and not destination.startswith(folder_real + os.sep):
        raise ValueError("Upload path escapes the Familiar's own folder.")

    file_storage.save(destination)
    return destination


def _touch_familiar(slug: str, **fields) -> None:
    """Update arbitrary columns on a familiars row plus updated_at.

    Args:
        slug: Familiar slug
        **fields: column=value pairs to SET (values are trusted callers only — this is
            an internal helper, not exposed to request data directly)

    Returns:
        None
    """
    fields['updated_at'] = datetime.utcnow().isoformat()
    set_clause = ', '.join(f"{col} = ?" for col in fields)
    db = open_platform_db()
    try:
        db.execute(
            f"UPDATE familiars SET {set_clause} WHERE slug = ?",
            (*fields.values(), slug)
        )
        db.commit()
    finally:
        db.close()


def update_familiar_names(slug: str, familiar_name: str = None, project_name: str = None) -> dict:
    """Edit a Familiar's display names (FAMILIARS.md §4 — reshuffle/edit anytime, 6.5.7).

    Only updates the fields actually provided; the slug/folder/subdomain never change
    here — renaming a Familiar's display text doesn't move its folder or break its URL.

    Args:
        slug: Familiar slug
        familiar_name: new Familiar Name, or None to leave unchanged
        project_name: new Project Name, or None to leave unchanged

    Returns:
        The updated familiars row dict

    Raises:
        ValueError: slug not found, or both names are blank/None (nothing to update)
    """
    if not get_familiar_by_slug(slug):
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    updates = {}
    if familiar_name and familiar_name.strip():
        updates['familiar_name'] = familiar_name.strip()
    if project_name and project_name.strip():
        updates['project_name'] = project_name.strip()
    if not updates:
        raise ValueError("Nothing to update — provide a new Familiar Name and/or Project Name.")

    _touch_familiar(slug, **updates)
    return get_familiar_by_slug(slug)


def update_familiar_custom_domain(slug: str, custom_domain: str = None) -> dict:
    """Attach, change, or clear a Familiar's custom domain (2026-08-26 addition).

    Unlike update_familiar_names(), an explicit blank/None here is meaningful (clears the
    domain) rather than "leave unchanged" — a Familiar's custom domain is one value, not
    a set of optional fields, so there's no ambiguity to resolve the way there is between
    familiar_name/project_name. Callers that want to leave it untouched simply don't call
    this function at all (see kotodama_admin/routes.py's familiar_edit()).

    Args:
        slug: Familiar slug
        custom_domain: new domain (e.g. "www.masterkoldo.com"), or None/blank to remove
            the Familiar's custom domain entirely (it keeps resolving at its own
            <slug>.<BASE_DOMAIN> subdomain either way)

    Returns:
        The updated familiars row dict

    Raises:
        ValueError: slug not found, or custom_domain is already claimed by a Vessel or
            another Familiar
    """
    if not get_familiar_by_slug(slug):
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    custom_domain = (custom_domain or '').strip() or None
    if custom_domain and not is_custom_domain_available(custom_domain, exclude_familiar_slug=slug):
        raise ValueError(f"Custom domain '{custom_domain}' is already in use by a Vessel or another Familiar.")

    _touch_familiar(slug, custom_domain=custom_domain)
    return get_familiar_by_slug(slug)


def reroll_familiar_name(slug: str) -> dict:
    """Generate a fresh procedural Familiar Name and save it immediately.

    Args:
        slug: Familiar slug

    Returns:
        The updated familiars row dict

    Raises:
        ValueError: slug not found
    """
    if not get_familiar_by_slug(slug):
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    _touch_familiar(slug, familiar_name=generate_familiar_name())
    return get_familiar_by_slug(slug)


def regenerate_familiar_avatar(slug: str) -> dict:
    """Regenerate a Familiar's avatar (FAMILIARS.md §4.2 — rerollable anytime, 6.5.7).

    Calls the same generate_avatar() used at creation time; a new image overwrites the
    old one at the same "<slug>.png" path, or falls back to the shared placeholder on
    failure exactly as it does during creation.

    Args:
        slug: Familiar slug

    Returns:
        The updated familiars row dict

    Raises:
        ValueError: slug not found
    """
    if not get_familiar_by_slug(slug):
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    avatar = generate_avatar(slug)
    _touch_familiar(
        slug,
        avatar_asset_path=avatar['avatar_asset_path'],
        avatar_generation_prompt=avatar['avatar_generation_prompt'],
    )
    return get_familiar_by_slug(slug)


def set_familiar_status(slug: str, status: str) -> dict:
    """Toggle a Familiar between active and suspended (soft, reversible — 6.5.7b).

    Unlike familiar_service.delete_familiar(), nothing is removed from disk here — the
    folder, avatar, and registry row all stay put. A suspended Familiar simply stops
    resolving for visitors (vessel_engine/familiars_bp.py checks this column before
    serving) until it's reactivated; the dashboard still lists it either way.

    Args:
        slug: Familiar slug
        status: 'active' or 'suspended'

    Returns:
        The updated familiars row dict

    Raises:
        ValueError: slug not found, or status is not 'active'/'suspended'
    """
    if status not in ('active', 'suspended'):
        raise ValueError(f"Invalid status '{status}'. Must be 'active' or 'suspended'.")
    if not get_familiar_by_slug(slug):
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    _touch_familiar(slug, status=status)
    return get_familiar_by_slug(slug)
