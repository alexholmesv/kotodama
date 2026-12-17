"""Familiar creation and registry lookup (FAMILIARS.md, MASTER_PLAN.md Phase 6.5).

A Familiar is not a Vessel — no runes, no arcana_tier, no module system, no tenant
database. This module deliberately mirrors the shape of tenant_service.py (the Vessel
equivalent) without sharing code with it, per AI_LAWS Law 10: the two concepts are kept
architecturally separate even though they now share one flat subdomain namespace.

Post-creation editing (rename, reroll, regenerate avatar) and file uploads live in
familiar_edit_service.py — split out to keep this file under AI_LAWS Law 2's 400-line
limit, and because "create a Familiar" and "edit/upload to an existing one" are
different enough concerns to warrant separate files.
"""
import os
import re
import shutil
import subprocess
import uuid
from datetime import datetime

from database import open_platform_db
from scripts.provision_new_instance import VALID_SLUG
from shared_backend.services.familiar_domain_service import is_custom_domain_available
from vessel_engine.familiars.naming import generate_familiar_name
from vessel_engine.familiars.avatar import generate_avatar, PLACEHOLDER_ASSET_PATH, AVATAR_DIR

# Default, production folder name. Overridable via the FAMILIARS_DIR env var — tests set
# this to redirect Familiar creation into a tmp_path instead of the real repo tree,
# mirroring the INSTANCES_DIR env var already used the same way for Vessels
# (database.py, app.py, scripts/provision_new_instance.py all read it the same live,
# per-call way rather than freezing it at import time).
FAMILIARS_DIR = 'familiars'
README_TEMPLATE_PATH = os.path.join('familiar_templates', 'FAMILIAR_README_TEMPLATE.md')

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


def _write_familiar_readme(folder_path: str, slug: str, familiar_name: str, project_name: str) -> None:
    """Copy familiar_templates/FAMILIAR_README_TEMPLATE.md into the new Familiar's folder.

    Fills in the {{FAMILIAR_NAME}}/{{PROJECT_NAME}}/{{SLUG}}/{{SUBDOMAIN}} placeholders.
    Per FAMILIARS.md §6, this README is the Familiar's *only* documentation and is never
    read by Kotodama itself — a missing/unreadable template here must not block Familiar
    creation, so failures are logged and swallowed, not raised.

    Args:
        folder_path: the new Familiar's folder (README.md is written here)
        slug: Familiar slug (fills {{SLUG}}, used to build {{SUBDOMAIN}})
        familiar_name: fills {{FAMILIAR_NAME}}
        project_name: fills {{PROJECT_NAME}}

    Returns:
        None
    """
    try:
        with open(README_TEMPLATE_PATH, 'r') as f:
            content = f.read()
    except OSError as exc:
        print(f"[familiar_service] WARNING: could not read README template ({exc}). Skipping.")
        return

    content = (
        content
        .replace('{{FAMILIAR_NAME}}', familiar_name)
        .replace('{{PROJECT_NAME}}', project_name)
        .replace('{{SLUG}}', slug)
        .replace('{{SUBDOMAIN}}', f"{slug}.localhost")
    )
    with open(os.path.join(folder_path, 'README.md'), 'w') as f:
        f.write(content)


def _own_repo_env() -> dict:
    """The environment for git commands that must act on the Familiar's own new repo, nowhere else.

    Inside a git hook (e.g. the pre-push hook that runs the test suite), git exports GIT_DIR and friends
    pointing at the Kotodama repo. Without removing them, `git init` here re-initialises THAT repo
    (from a worktree it sets core.bare = true and breaks every checkout; seen 2026-12-17) and
    `git add` / `git commit` would write into it. Author/committer identity is kept.
    """
    keep = ('GIT_AUTHOR_', 'GIT_COMMITTER_')
    return {k: v for k, v in os.environ.items() if not k.startswith('GIT_') or k.startswith(keep)}


def _create_familiar_folder(slug: str, familiar_name: str, project_name: str) -> str:
    """Create familiars/<slug>/ with a placeholder index.html, README, and a plain git repo.

    Deliberately NOT registered as a Kotodama submodule (FAMILIARS.md §2) — a Familiar's
    git history has no relationship to Kotodama's or any Vessel's. git init failures are
    logged, not fatal — a Familiar with no git history still works, it just has no
    version control until the user sets it up themselves.

    Args:
        slug: Familiar slug (folder name)
        familiar_name: used to personalize README.md
        project_name: used to personalize both index.html and README.md

    Returns:
        Relative folder path, e.g. "familiars/abraxas-tarot-reading"
    """
    familiars_root = os.environ.get('FAMILIARS_DIR', FAMILIARS_DIR)
    folder_path = os.path.join(familiars_root, slug)
    os.makedirs(folder_path, exist_ok=True)

    index_path = os.path.join(folder_path, 'index.html')
    with open(index_path, 'w') as f:
        f.write(_PLACEHOLDER_INDEX_HTML.format(project_name=project_name))

    _write_familiar_readme(folder_path, slug, familiar_name, project_name)

    env = _own_repo_env()
    try:
        subprocess.run(['git', 'init'], cwd=folder_path, capture_output=True, check=True, env=env)
        subprocess.run(['git', 'add', '-A'], cwd=folder_path, capture_output=True, check=True, env=env)
        subprocess.run(
            ['git', 'commit', '-m', f'Initial Familiar scaffold: {slug}'],
            cwd=folder_path, capture_output=True, check=True, env=env,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"[familiar_service] WARNING: git init failed for '{slug}' ({exc}). Skipping.")

    return folder_path


def create_familiar(
    project_name: str,
    familiar_name: str = None,
    git_remote_url: str = None,
    custom_domain: str = None,
) -> dict:
    """Create a new Familiar: folder, plain git repo, avatar, and registry row.

    Args:
        project_name: required — what the app actually is/does, e.g. "Tarot Reading"
        familiar_name: optional user override; if omitted, one is generated via
            vessel_engine.familiars.naming.generate_familiar_name()
        git_remote_url: optional. When given, this Familiar is backed by its own external
            git repo (e.g. a Familiar built and pushed elsewhere, like Caelorum) instead of
            a blank local scaffold. The blank-scaffold placeholder index.html/README/git-init
            is skipped — the folder is left for shared_backend.services.familiar_sync_service
            to populate via clone, either on next boot (start.sh) or an on-demand "Sync from
            Git" admin action. See db_init.py's migrate_familiars_git_remote_url for why this
            column exists: without it, a Familiar's real files had no path to production.
        custom_domain: optional, e.g. "www.masterkoldo.com" (2026-08-26 addition). Exact
            Host-header match only — see get_familiar_by_host() below and
            is_custom_domain_available()'s docstring for why "www." and the bare apex are
            treated as two distinct values, not aliases of each other. Can also be set
            later via familiar_edit_service.update_familiar_custom_domain() — this isn't
            the only way to attach one.

    Returns:
        dict of the inserted familiars row

    Raises:
        ValueError: project_name is blank, the derived slug is already taken by a Vessel
            or another Familiar, or custom_domain is already claimed by a Vessel or
            another Familiar
    """
    project_name = (project_name or '').strip()
    if not project_name:
        raise ValueError("Project name is required.")

    familiar_name = (familiar_name or '').strip() or generate_familiar_name()
    git_remote_url = (git_remote_url or '').strip() or None
    custom_domain = (custom_domain or '').strip() or None

    slug = _slugify(familiar_name, project_name)
    if not VALID_SLUG.match(slug):
        raise ValueError(f"Could not derive a valid slug from '{familiar_name}-{project_name}'.")
    if not is_slug_available(slug):
        raise ValueError(f"Slug '{slug}' is already in use by a Vessel or another Familiar.")
    if custom_domain and not is_custom_domain_available(custom_domain):
        raise ValueError(f"Custom domain '{custom_domain}' is already in use by a Vessel or another Familiar.")

    if git_remote_url:
        # Imported Familiar — leave the folder for familiar_sync_service to clone into.
        # No placeholder scaffold, no git init: cloning into a pre-populated directory
        # would conflict with it.
        familiars_root = os.environ.get('FAMILIARS_DIR', FAMILIARS_DIR)
        folder_path = os.path.join(familiars_root, slug)
    else:
        folder_path = _create_familiar_folder(slug, familiar_name, project_name)

    avatar_dir = os.environ.get('FAMILIAR_AVATAR_DIR', AVATAR_DIR)
    avatar = generate_avatar(slug, avatar_dir=avatar_dir)

    subdomain = f"{slug}.localhost"  # matches the dev-mode convention vessels use; see FAMILIARS.md §1.1
    familiar_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    db = open_platform_db()
    try:
        db.execute(
            """INSERT INTO familiars
                   (id, slug, familiar_name, project_name, subdomain, folder_path,
                    avatar_asset_path, avatar_generation_prompt, git_remote_url, custom_domain,
                    health_status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?)""",
            (familiar_id, slug, familiar_name, project_name, subdomain, folder_path,
             avatar['avatar_asset_path'], avatar['avatar_generation_prompt'], git_remote_url,
             custom_domain, now, now)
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
        'git_remote_url': git_remote_url,
        'custom_domain': custom_domain,
        'health_status': 'ok',
        'status': 'active',
        'created_at': now,
        'updated_at': now,
    }


def delete_familiar(slug: str) -> None:
    """Permanently delete a Familiar: its folder, generated avatar, and registry row.

    Destructive and irreversible (MASTER_PLAN.md 6.5.7b — added after a user reported a
    duplicated Familiar with no way to remove it). The Scrying Pool UI must confirm this
    through the .scrim/.dialog pattern before calling it — never wired to a bare button.
    Folder removal (including its own plain git history, since it's not a submodule) and
    avatar cleanup happen before the registry row is deleted, so a failure partway through
    leaves the row in place for a retry instead of orphaning files with no record of them.

    Args:
        slug: Familiar slug

    Raises:
        ValueError: slug not found
    """
    familiar = get_familiar_by_slug(slug)
    if not familiar:
        raise ValueError(f"No Familiar found for slug '{slug}'.")

    folder_path = familiar['folder_path']
    if os.path.isdir(folder_path):
        shutil.rmtree(folder_path)

    avatar_path = familiar.get('avatar_asset_path')
    if avatar_path and avatar_path != PLACEHOLDER_ASSET_PATH and os.path.isfile(avatar_path):
        os.remove(avatar_path)

    db = open_platform_db()
    try:
        db.execute("DELETE FROM familiars WHERE slug = ?", (slug,))
        db.commit()
    finally:
        db.close()


def refresh_familiar_health() -> None:
    """Check folder existence for every Familiar and update health_status accordingly.

    Called on Scrying Pool dashboard load (FAMILIARS.md §5 isolation contract) — a missing
    folder degrades to a health_status update here, never an exception. This is the one
    place that WRITES health_status; vessel_engine/familiars_bp.py (the visitor-facing
    hosting path) only reads folder existence for its own 404 handling and never writes.

    Returns:
        None
    """
    db = open_platform_db()
    try:
        rows = db.execute("SELECT slug, folder_path, health_status FROM familiars").fetchall()
        now = datetime.utcnow().isoformat()
        for row in rows:
            slug, folder_path, current_status = row[0], row[1], row[2]
            new_status = 'ok' if os.path.isdir(folder_path) else 'missing_folder'
            if new_status != current_status:
                db.execute(
                    "UPDATE familiars SET health_status = ?, last_health_check = ?, updated_at = ? "
                    "WHERE slug = ?",
                    (new_status, now, now, slug)
                )
            else:
                db.execute(
                    "UPDATE familiars SET last_health_check = ? WHERE slug = ?",
                    (now, slug)
                )
        db.commit()
    finally:
        db.close()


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
