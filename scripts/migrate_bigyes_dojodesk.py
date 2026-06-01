"""
Migration: Inject BigYes and DojoDesk into Kotodama as vessel instances.

1. Creates instances/bigyes and instances/dojodesk from their respective
   templates_forge archetypes, overlaying the actual source app templates.
2. Initialises a git repo + initial commit inside each instance directory.
3. Attempts submodule registration (skipped if Kotodama root is not a git repo).
4. Initialises isolated tenant SQLite DBs.
5. Inserts tenant records with deterministic IDs and use_multirole_views=True.
"""

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

BIGYES_SOURCE = os.path.expanduser('~/Documents/Coding/bigyes')
DOJODESK_SOURCE = os.path.expanduser('~/Documents/Coding/dojodesk')
INSTANCES_DIR = os.path.join(PROJECT_ROOT, os.environ.get('INSTANCES_DIR', 'instances'))
FORGE_DIR = os.path.join(PROJECT_ROOT, 'templates_forge')

VESSELS = [
    {
        'id': 'tenant_bigyes',
        'slug': 'bigyes',
        'name': 'BigYes Theatre',
        'subdomain': 'bigyes',
        'business_type': 'school',
        'schema_prefix': 'by',
        'archetype': 'school',
        'source_dir': BIGYES_SOURCE,
        'source_templates': os.path.join(BIGYES_SOURCE, 'templates'),
        'source_static': None,  # bigyes has no static dir
    },
    {
        'id': 'tenant_dojodesk',
        'slug': 'dojodesk',
        'name': 'DojoDesk',
        'subdomain': 'dojodesk',
        'business_type': 'dojo',
        'schema_prefix': 'dd',
        'archetype': 'dojo',
        'source_dir': DOJODESK_SOURCE,
        'source_templates': os.path.join(DOJODESK_SOURCE, 'app', 'templates'),
        'source_static': os.path.join(DOJODESK_SOURCE, 'app', 'static'),
    },
]


def _run(cmd, cwd, check=True):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check)


def step1_create_directories(vessel):
    """Copy archetype seed from templates_forge, then overlay source app templates."""
    slug = vessel['slug']
    archetype = vessel['archetype']
    instance_path = os.path.join(INSTANCES_DIR, slug)

    if os.path.exists(instance_path):
        print(f"  [skip]   instances/{slug} already exists — skipping copy")
        return instance_path

    # Seed from templates_forge archetype
    forge_src = os.path.join(FORGE_DIR, archetype)
    shutil.copytree(forge_src, instance_path)
    gitkeep = os.path.join(instance_path, '.gitkeep')
    if os.path.exists(gitkeep):
        os.remove(gitkeep)
    print(f"  [seed]   templates_forge/{archetype} → instances/{slug}/")

    # Overlay source app templates
    src_templates = vessel['source_templates']
    if os.path.isdir(src_templates):
        dst_templates = os.path.join(instance_path, 'templates')
        if os.path.exists(dst_templates):
            shutil.rmtree(dst_templates)
        shutil.copytree(src_templates, dst_templates)
        print(f"  [tmpl]   {src_templates} → instances/{slug}/templates/")

    # Overlay source app static assets (if present)
    src_static = vessel['source_static']
    if src_static and os.path.isdir(src_static):
        dst_static = os.path.join(instance_path, 'static')
        if os.path.exists(dst_static):
            shutil.rmtree(dst_static)
        shutil.copytree(src_static, dst_static)
        print(f"  [static] {src_static} → instances/{slug}/static/")

    return instance_path


def step2_git_init(instance_path, slug):
    """Initialize a git repo, stage all files, and commit."""
    git_dir = os.path.join(instance_path, '.git')
    if os.path.exists(git_dir):
        print(f"  [git]    instances/{slug} already has a git repo — skipping init")
        return True
    try:
        _run(['git', 'init'], cwd=instance_path)
        _run(['git', 'add', '-A'], cwd=instance_path)
        _run(
            ['git', 'commit', '-m', f'Initial seed: {slug} vessel provisioned by Kotodama'],
            cwd=instance_path,
        )
        print(f"  [git]    Initialized repo and committed in instances/{slug}/")
        return True
    except subprocess.CalledProcessError as exc:
        print(f"  [git]    WARNING: git init failed ({exc.stderr.strip()}). Continuing.")
        return False


def step3_register_submodule(instance_path, slug):
    """Register as a git submodule in the parent repo (skipped if not a git repo)."""
    git_dir = os.path.join(PROJECT_ROOT, '.git')
    if not os.path.exists(git_dir):
        print(f"  [submod] Kotodama root is not a git repo — skipping submodule registration.")
        print(f"           Run later: git init && git submodule add ./instances/{slug}")
        return

    rel_path = os.path.relpath(instance_path, PROJECT_ROOT)
    try:
        _run(['git', 'submodule', 'add', rel_path, rel_path], cwd=PROJECT_ROOT, check=False)
        _run(['git', 'add', '.gitmodules', rel_path], cwd=PROJECT_ROOT, check=False)
        print(f"  [submod] Registered instances/{slug} as a git submodule.")
    except Exception as exc:
        print(f"  [submod] WARNING: submodule registration failed ({exc}). Continuing.")


def step4_init_tenant_db(slug, schema_prefix):
    """Initialize the isolated tenant SQLite database."""
    from db_init import init_tenant_db
    init_tenant_db(slug, schema_prefix)
    print(f"  [db]     Tenant DB initialized at instances/{slug}/{slug}.db")


def step5_create_tenant_record(vessel, instance_path):
    """Insert the tenant record with a deterministic ID and use_multirole_views=True."""
    from database import open_platform_db
    from shared_backend.auth.crypto import encrypt_config

    db = open_platform_db()
    existing = db.execute("SELECT id FROM tenants WHERE id = ? OR slug = ?",
                          (vessel['id'], vessel['slug'])).fetchone()
    if existing:
        print(f"  [tenant] Tenant '{vessel['slug']}' already registered — skipping insert")
        db.close()
        return

    config = {
        "use_multirole_views": True,
        "features": {
            "financial_ledger": True,
            "client_crud": True,
            "email_notifications": True,
            "google_drive_backup": False,
        }
    }
    encrypted_config = encrypt_config(json.dumps(config))
    now = datetime.utcnow().isoformat()

    db.execute(
        """INSERT INTO tenants
               (id, slug, name, subdomain, status, business_type, schema_prefix,
                instance_path, custom_domain, config, created_at, updated_at)
           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, NULL, ?, ?, ?)""",
        (
            vessel['id'],
            vessel['slug'],
            vessel['name'],
            vessel['subdomain'],
            vessel['business_type'],
            vessel['schema_prefix'],
            f"instances/{vessel['slug']}",
            encrypted_config,
            now,
            now,
        )
    )
    db.commit()
    db.close()
    print(f"  [tenant] Record inserted: id={vessel['id']}, slug={vessel['slug']}, "
          f"use_multirole_views=True")


def provision_vessel(vessel):
    slug = vessel['slug']
    print(f"\n{'='*60}")
    print(f"  Provisioning: {vessel['name']} ({slug})")
    print(f"{'='*60}")

    instance_path = step1_create_directories(vessel)
    step2_git_init(instance_path, slug)
    step3_register_submodule(instance_path, slug)
    step4_init_tenant_db(slug, vessel['schema_prefix'])
    step5_create_tenant_record(vessel, instance_path)

    print(f"\n  [done]   {vessel['name']} locked into Kotodama matrix.")
    return instance_path


def main():
    results = {}
    for vessel in VESSELS:
        path = provision_vessel(vessel)
        results[vessel['slug']] = path

    # Verify tenant records
    from database import open_platform_db
    db = open_platform_db()
    rows = db.execute(
        "SELECT id, slug, name, subdomain, business_type, schema_prefix FROM tenants"
    ).fetchall()
    db.close()

    print(f"\n{'='*60}")
    print("  STATUS CONFIRMATION MATRIX")
    print(f"{'='*60}")
    print(f"  {'ID':<20} {'SLUG':<12} {'NAME':<20} {'TYPE':<10} {'PREFIX'}")
    print(f"  {'-'*20} {'-'*12} {'-'*20} {'-'*10} {'-'*6}")
    for row in rows:
        print(f"  {row[0]:<20} {row[1]:<12} {row[2]:<20} {row[3]:<10} {row[5]}")

    print(f"\n  Flask context: http://localhost:5004/{os.environ.get('ADMIN_SECRET_PATH', 'kami_k9x7_sanctum')}/vessels")
    print(f"{'='*60}")
    print("  Both vessels securely locked into the Kotodama matrix.\n")


if __name__ == '__main__':
    main()
