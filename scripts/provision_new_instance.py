"""
Step 8 — Onboarding Automation
Provision a new vessel instance from a templates_forge archetype.

Usage:
  python scripts/provision_new_instance.py \\
      --slug bigyes \\
      --name "BigYes Theater" \\
      --subdomain bigyes.localhost \\
      --archetype school \\
      [--custom-domain bigyes.com] \\
      [--no-git]

What this does:
  1. Validates inputs and checks uniqueness
  2. Copies the archetype seed from templates_forge/ to instances/{slug}/
  3. Runs `git init` inside the instance folder
  4. Creates the initial commit
  5. Registers the instance as a submodule in the parent repo (.gitmodules)
  6. Initialises the tenant SQLite DB (all tables with schema prefix)
  7. Creates the tenant record in the platform DB with encrypted default config
  8. Prints a summary ready for KamiSama to use
"""

import os
import sys
import re
import shutil
import argparse
import subprocess
from pathlib import Path

# Make sure project root is on sys.path when run directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv()


VALID_SLUG = re.compile(r'^[a-z0-9][a-z0-9\-]{1,48}[a-z0-9]$')
ARCHETYPES = ('base', 'school', 'dojo', 'gym', 'retailer', 'producer', 'performing_arts_school')


def _run(cmd: list[str], cwd: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check)


def _slug_to_prefix(slug: str) -> str:
    return slug.replace('-', '_')


def validate_inputs(slug: str, subdomain: str, archetype: str, instances_dir: str, forge_dir: str, force_clean: bool = False):
    """Validate vessel provisioning inputs.

    Args:
        slug: Vessel identifier
        subdomain: Subdomain for vessel
        archetype: Template archetype (base, school, dojo, gym, retailer, producer, performing_arts_school)
        instances_dir: Path to instances directory
        forge_dir: Path to templates_forge directory
        force_clean: If True, allow cleaning existing instance folder

    Raises:
        ValueError: Invalid slug or archetype, or duplicate registration
        FileNotFoundError: Archetype template not found
        FileExistsError: Instance already exists and force_clean=False
    """
    if not VALID_SLUG.match(slug):
        raise ValueError(f"Invalid slug '{slug}'. Use lowercase letters, digits, hyphens (min 3 chars).")
    if archetype not in ARCHETYPES:
        raise ValueError(f"Unknown archetype '{archetype}'. Choose from: {', '.join(ARCHETYPES)}")

    instance_path = os.path.join(instances_dir, slug)
    if os.path.exists(instance_path) and not force_clean:
        raise FileExistsError(f"Instance directory already exists: {instance_path}. Use force_clean=True to redeploy.")

    forge_path = os.path.join(forge_dir, archetype)
    if not os.path.isdir(forge_path):
        raise FileNotFoundError(f"Archetype template not found: {forge_path}")

    from database import open_platform_db
    db = open_platform_db()
    existing = db.execute("SELECT id FROM vessels WHERE vessel_slug = ? OR subdomain = ?",
                          (slug, subdomain)).fetchone()
    db.close()
    if existing:
        raise ValueError(f"Slug or subdomain already registered in platform DB.")


def copy_archetype(slug: str, archetype: str, instances_dir: str, forge_dir: str, force_clean: bool = False) -> str:
    """Copy archetype template to instance folder.

    If force_clean=True and instance folder exists, clean it (preserving .git) before copying.

    Args:
        slug: Vessel identifier
        archetype: Template archetype name
        instances_dir: Path to instances directory
        forge_dir: Path to templates_forge directory
        force_clean: If True, clean existing instance folder before copying

    Returns:
        Path to the instance folder
    """
    src = os.path.join(forge_dir, archetype)
    dst = os.path.join(instances_dir, slug)

    # If instance exists and force_clean is set, clean it first (preserve .git)
    if os.path.exists(dst) and force_clean:
        from vessel_backup_restore import clean_vessel
        project_root = str(Path(__file__).resolve().parent.parent)
        clean_vessel(project_root, slug, preserve_git=True)
        print(f"  [clean]  Cleaned {dst} (preserved .git)")

    # If instance doesn't exist, create it and copy; if it exists and was just cleaned, now it's empty
    if not os.path.exists(dst):
        shutil.copytree(src, dst)
    else:
        # Folder exists but wasn't cleaned — copy files into it
        for item in os.listdir(src):
            src_item = os.path.join(src, item)
            dst_item = os.path.join(dst, item)
            if os.path.isdir(src_item):
                if os.path.exists(dst_item):
                    shutil.rmtree(dst_item)
                shutil.copytree(src_item, dst_item)
            else:
                shutil.copy2(src_item, dst_item)

    # Remove the archetype .gitkeep if present at root
    gitkeep = os.path.join(dst, '.gitkeep')
    if os.path.exists(gitkeep):
        os.remove(gitkeep)
    print(f"  [copy]   {src} → {dst}")
    return dst


def git_init_instance(instance_path: str, slug: str) -> bool:
    try:
        _run(['git', 'init'], cwd=instance_path)
        _run(['git', 'add', '-A'], cwd=instance_path)
        _run(
            ['git', 'commit', '-m', f'Initial seed: {slug} vessel provisioned by Kotodama'],
            cwd=instance_path,
        )
        print(f"  [git]    Initialized repository and created initial commit in {instance_path}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"  [git]    WARNING: git init failed ({exc}). Skipping git setup.")
        return False


def register_submodule(project_root: str, instance_path: str, slug: str):
    """
    Register the instance as a submodule in the parent repo.
    Skipped gracefully when the parent directory is not a git repository.
    """
    git_dir = os.path.join(project_root, '.git')
    if not os.path.exists(git_dir):
        print(f"  [submod] Parent directory is not a git repo — skipping submodule registration.")
        print(f"           To register later: git submodule add ./{os.path.relpath(instance_path, project_root)}")
        return

    rel_path = os.path.relpath(instance_path, project_root)
    try:
        _run(['git', 'submodule', 'add', rel_path, rel_path], cwd=project_root, check=False)
        _run(['git', 'add', '.gitmodules', rel_path], cwd=project_root, check=False)
        print(f"  [submod] Registered instances/{slug} as a git submodule.")
    except Exception as exc:
        print(f"  [submod] WARNING: Could not register submodule ({exc}).")


def _run_module_migrations(slug: str, schema_prefix: str, tenant_id: str, module_ids: list[str]) -> None:
    """Run run_migrations(tenant) for each selected optional module.

    run_migrations() calls get_tenant_db(), which caches connections on
    Flask's request-scoped `g` object (database.py). provision() can run
    either standalone (CLI) or inside an active web request (conjure_vessel),
    so push the app's own context for the duration of this call regardless —
    same convention scripts/enable_module.py uses, and app contexts nest
    safely when one is already active.

    Args:
        slug: vessel slug
        schema_prefix: table prefix for this vessel
        tenant_id: platform vessels.id for the newly created tenant
        module_ids: module identifiers to initialize (e.g. ['shows'])
    """
    tenant = {'id': tenant_id, 'vessel_slug': slug, 'schema_prefix': schema_prefix}
    from app import app as _flask_app
    with _flask_app.app_context():
        for module_id in module_ids:
            module = __import__(f'vessel_engine.modules.{module_id}', fromlist=[module_id])
            if not hasattr(module, 'run_migrations'):
                print(f"  [module] WARNING: '{module_id}' has no run_migrations — skipped")
                continue
            module.run_migrations(tenant)
            print(f"  [module] Migrations run for '{module_id}'")


def provision(
    slug: str,
    name: str,
    subdomain: str,
    archetype: str,
    custom_domain: str = None,
    enable_git: bool = True,
    force_clean: bool = False,
    config_overrides: dict = None,
    modules_to_migrate: list[str] = None,
) -> dict:
    """Provision a new Kotodama vessel instance.

    Copies archetype, initializes git, registers as submodule, creates tenant DB,
    and registers vessel in platform DB.

    Args:
        slug: Vessel identifier (lowercase, alphanumeric + hyphens)
        name: Display name for vessel
        subdomain: Subdomain (e.g., 'rayfitness.localhost')
        archetype: Template archetype (base, school, dojo, gym, retailer, producer, performing_arts_school)
        custom_domain: Optional custom domain
        enable_git: If True, initialize git repo and register submodule
        force_clean: If True, clean existing instance folder before reprovisioning
        config_overrides: optional dict merged into the vessel's default Runes
            at creation (e.g. {'features': {'shows': True}}) — passed straight
            through to create_tenant().
        modules_to_migrate: optional list of vessel_engine.modules.<id> module
            ids whose run_migrations(tenant) should run immediately after the
            tenant record is created, so an optional module selected at
            provisioning time has its schema ready before first page load.
            Each id is expected to already be reflected as enabled in
            config_overrides['features'] — this list only controls which
            modules get their tables created, not what's stored in Runes.

    Returns:
        Dict with tenant_id, slug, instance_path
    """
    project_root = str(Path(__file__).resolve().parent.parent)
    instances_dir = os.path.join(project_root, os.environ.get('INSTANCES_DIR', 'instances'))
    forge_dir = os.path.join(project_root, 'templates_forge')
    schema_prefix = _slug_to_prefix(slug)

    print(f"\n{'='*60}")
    print(f"  Provisioning vessel: {name} ({slug})")
    if force_clean:
        print(f"  Mode: REDEPLOY (force_clean=True)")
    print(f"{'='*60}")

    # 1. Validate
    validate_inputs(slug, subdomain, archetype, instances_dir, forge_dir, force_clean=force_clean)
    print(f"  [valid]  Inputs OK")

    # 2. Copy archetype seed
    instance_path = copy_archetype(slug, archetype, instances_dir, forge_dir, force_clean=force_clean)

    # 3. Git init + initial commit
    git_ok = False
    if enable_git:
        git_ok = git_init_instance(instance_path, slug)
        if git_ok:
            register_submodule(project_root, instance_path, slug)

    # 4. Initialize tenant SQLite DB
    from db_init import init_tenant_db
    init_tenant_db(slug, schema_prefix)

    # 5. Create tenant record in platform DB
    from shared_backend.services.tenant_service import create_tenant
    tenant_id = create_tenant(
        slug=slug,
        name=name,
        subdomain=subdomain,
        business_type=archetype,
        schema_prefix=schema_prefix,
        instance_path=instance_path,
        custom_domain=custom_domain,
        config_overrides=config_overrides,
    )

    # 6. Run schema migrations for any optional modules selected at provisioning
    #    time, so their tables exist before the vessel's first page load.
    if modules_to_migrate:
        _run_module_migrations(slug, schema_prefix, tenant_id, modules_to_migrate)

    print(f"\n{'='*60}")
    print(f"  Vessel provisioned successfully!")
    print(f"  ID:       {tenant_id}")
    print(f"  Slug:     {slug}")
    print(f"  Name:     {name}")
    print(f"  Archetype:{archetype}")
    print(f"  Subdomain:{subdomain}")
    print(f"  DB:       {instances_dir}/{slug}/{slug}.db")
    print(f"  Git:      {'initialized' if git_ok else 'skipped'}")
    print(f"\n  Next: summon the vessel owner from the admin panel:")
    admin_path = os.environ.get('ADMIN_SECRET_PATH', 'admin')
    print(f"  http://localhost:5004/{admin_path}/vessels/{slug}/summon-owner")
    print(f"{'='*60}\n")

    return {'tenant_id': tenant_id, 'slug': slug, 'instance_path': instance_path}


def main():
    parser = argparse.ArgumentParser(description='Provision a new Kotodama vessel instance.')
    parser.add_argument('--slug', required=True, help='URL-safe identifier (e.g. bigyes)')
    parser.add_argument('--name', required=True, help='Display name (e.g. "BigYes Theater")')
    parser.add_argument('--subdomain', required=True, help='Subdomain (e.g. bigyes.localhost)')
    parser.add_argument('--archetype', required=True, choices=ARCHETYPES,
                        help='Template archetype to seed from')
    parser.add_argument('--custom-domain', default=None, help='Optional custom domain')
    parser.add_argument('--no-git', action='store_true', help='Skip git init and submodule setup')
    parser.add_argument('--force-clean', action='store_true',
                        help='Clean existing instance folder before reprovisioning (preserves .git)')
    args = parser.parse_args()

    try:
        provision(
            slug=args.slug,
            name=args.name,
            subdomain=args.subdomain,
            archetype=args.archetype,
            custom_domain=args.custom_domain,
            enable_git=not args.no_git,
            force_clean=args.force_clean,
        )
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"\n[ERROR] {exc}")
        sys.exit(1)


if __name__ == '__main__':
    main()
