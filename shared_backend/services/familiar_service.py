"""Familiar registration and lookup (FAMILIARS.md, MASTER_PLAN.md Phase 6.5).

A Familiar is not a Vessel — no runes, no arcana_tier, no module system, no tenant
database. This module deliberately mirrors the shape of tenant_service.py (the Vessel
equivalent) without sharing code with it, per AI_LAWS Law 10: the two concepts are kept
architecturally separate even though they now share one flat subdomain namespace.
"""
import os
import re
import subprocess
import uuid
from datetime import datetime

from werkzeug.utils import secure_filename

from database import open_platform_db
from scripts.provision_new_instance import VALID_SLUG
from vessel_engine.familiars.naming import generate_familiar_name
from vessel_engine.familiars.avatar import generate_avatar

FAMILIARS_DIR = 'familiars'

# Baseline upload hygiene (FAMILIARS.md §1.5) — an allowlist, not "active scanning" of
# content (explicitly declined). No server-executable extension is ever accepted here,
# regardless of future edits to this set — Flask never executes anything under
# familiars/ server-side (FAMILIARS.md §1.1, zero-exception rule).
ALLOWED_UPLOAD_EXTENSIONS = {
    '.html', '.htm', '.css', '.js', '.json', '.png', '.jpg', '.jpeg', '.gif',
    '.svg', '.webp', '.woff', '.woff2', '.ttf', '.ico', '.txt',
}
_PLACEHOLDER_INDEX_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{project_name}</title></head>
<body>
  <p>{project_name} — a Familiar hosted by Kotodama. Replace this file to begin.</p>
</body>
</html>
"""


def is_slug_available(slug: str) -> bool:
    """Check whether a slug is free to use for a new Familiar.

    Vessels and Familiars share one flat subdomain namespace (`<slug>.kotodamaapp.com`
    for both, see FAMILIARS.md §1.1) — a slug already claimed by either must be rejected
    for the other. SQLite can't express a uniqueness constraint spanning two separate
    tables, so this check is enforced here in application code instead, and must be
    called before any INSERT into either `vessels` or `familiars`.

    Args:
        slug: candidate slug (already validated for character set/length by the caller —
            see VALID_SLUG below)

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


def _slugify(familiar_name: str, project_name: str) -> str:
    """Derive a URL/filesystem-safe slug from the Familiar and Project names.

    Joins "familiar_name-project_name", lowercases, replaces anything outside
    [a-z0-9-] with a hyphen, collapses repeats, and trims to satisfy VALID_SLUG
    (the same pattern scripts/provision_new_instance.py uses for Vessels).

    Args:
        familiar_name: e.g. "Abraxas"
        project_name: e.g. "Tarot Reading"

    Returns:
        A slug matching VALID_SLUG, e.g. "abraxas-tarot-reading"
    """
    raw = f"{familiar_name}-{project_name}".lower()
    raw = re.sub(r'[^a-z0-9-]+', '-', raw)
    raw = re.sub(r'-{2,}', '-', raw).strip('-')
    return raw[:50]


def _create_familiar_folder(slug: str, project_name: str) -> str:
    """Create familiars/<slug>/ with a placeholder index.html and a plain git repo.

    Deliberately NOT registered as a Kotodama submodule (FAMILIARS.md §2) — a Familiar's
    git history has no relationship to Kotodama's or any Vessel's. git init failures are
    logged, not fatal — a Familiar with no git history still works, it just has no
    version control until the user sets it up themselves.

    Args:
        slug: Familiar slug (folder name)
        project_name: used only to personalize the placeholder index.html

    Returns:
        Relative folder path, e.g. "familiars/abraxas-tarot-reading"
    """
    folder_path = os.path.join(FAMILIARS_DIR, slug)
    os.makedirs(folder_path, exist_ok=True)

    index_path = os.path.join(folder_path, 'index.html')
    with open(index_path, 'w') as f:
        f.write(_PLACEHOLDER_INDEX_HTML.format(project_name=project_name))

    try:
        subprocess.run(['git', 'init'], cwd=folder_path, capture_output=True, check=True)
        subprocess.run(['git', 'add', '-A'], cwd=folder_path, capture_output=True, check=True)
        subprocess.run(
            ['git', 'commit', '-m', f'Initial Familiar scaffold: {slug}'],
            cwd=folder_path, capture_output=True, check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"[familiar_service] WARNING: git init failed for '{slug}' ({exc}). Skipping.")

    return folder_path


def create_familiar(project_name: str, familiar_name: str = None) -> dict:
    """Create a new Familiar: folder, plain git repo, avatar, and registry row.

    Args:
        project_name: required — what the app actually is/does, e.g. "Tarot Reading"
        familiar_name: optional user override; if omitted, one is generated via
            vessel_engine.familiars.naming.generate_familiar_name()

    Returns:
        dict of the inserted familiars row

    Raises:
        ValueError: project_name is blank, or the derived slug is already taken by a
            Vessel or another Familiar
    """
    project_name = (project_name or '').strip()
    if not project_name:
        raise ValueError("Project name is required.")

    familiar_name = (familiar_name or '').strip() or generate_familiar_name()

    slug = _slugify(familiar_name, project_name)
    if not VALID_SLUG.match(slug):
        raise ValueError(f"Could not derive a valid slug from '{familiar_name}-{project_name}'.")
    if not is_slug_available(slug):
        raise ValueError(f"Slug '{slug}' is already in use by a Vessel or another Familiar.")

    folder_path = _create_familiar_folder(slug, project_name)
    avatar = generate_avatar(slug)

    subdomain = f"{slug}.localhost"  # matches the dev-mode convention vessels use; see FAMILIARS.md §1.1
    familiar_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    db = open_platform_db()
    try:
        db.execute(
            """INSERT INTO familiars
                   (id, slug, familiar_name, project_name, subdomain, folder_path,
                    avatar_asset_path, avatar_generation_prompt, health_status,
                    created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?)""",
            (familiar_id, slug, familiar_name, project_name, subdomain, folder_path,
             avatar['avatar_asset_path'], avatar['avatar_generation_prompt'], now, now)
        )
        db.commit()
    finally:
        db.close()

    return {
        'id': familiar_id,
        'slug': slug,
        'familiar_name': familiar_name,
        'project_name': project_name,
        'subdomain': subdomain,
        'folder_path': folder_path,
        'avatar_asset_path': avatar['avatar_asset_path'],
        'avatar_generation_prompt': avatar['avatar_generation_prompt'],
        'health_status': 'ok',
        'created_at': now,
        'updated_at': now,
    }


def get_all_familiars() -> list[dict]:
    """Fetch all Familiars, newest first.

    Returns:
        list of familiars row dicts
    """
    db = open_platform_db()
    try:
        rows = db.execute("SELECT * FROM familiars ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        db.close()


def get_familiar_by_slug(slug: str) -> dict | None:
    """Look up a single Familiar by slug.

    Args:
        slug: Familiar slug

    Returns:
        familiars row dict, or None if not found
    """
    db = open_platform_db()
    try:
        row = db.execute("SELECT * FROM familiars WHERE slug = ?", (slug,)).fetchone()
        return dict(row) if row else None
    finally:
        db.close()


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
