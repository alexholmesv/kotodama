"""
Step 10 — Capture Echo
Freeze an active, customised vessel instance back into templates_forge/
as a reusable archetype blueprint.

Usage:
  python scripts/extract_to_template.py \\
      --slug bigyes \\
      --output-name bigyes_v2 \\
      [--description "Customised BigYes layout after Q1 redesign"]

What this does:
  1. Reads the live instance at instances/{slug}/
  2. Copies templates/ and static/ into templates_forge/{output_name}/
  3. Sanitises any instance-specific runtime artefacts (*.db, .git/, __pycache__)
  4. Merges existing config.json metadata with the vessel's current config
  5. Writes a fresh config.json with updated display name and description
  6. Logs the Capture Echo action to the platform audit trail
"""

import os
import sys
import re
import shutil
import json
import argparse
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv()

SANITISE_PATTERNS = {
    '*.db', '*.sqlite3', '.git', '__pycache__', '*.pyc',
    '.env', '.env.local', 'node_modules',
}

VALID_NAME = re.compile(r'^[a-z0-9][a-z0-9_\-]{1,62}[a-z0-9]$')


def _should_skip(name: str) -> bool:
    import fnmatch
    return any(fnmatch.fnmatch(name, pat) for pat in SANITISE_PATTERNS)


def _copy_clean(src: str, dst: str):
    """Recursively copy src to dst, skipping sanitised patterns."""
    os.makedirs(dst, exist_ok=True)
    for entry in os.listdir(src):
        if _should_skip(entry):
            continue
        s = os.path.join(src, entry)
        d = os.path.join(dst, entry)
        if os.path.isdir(s):
            _copy_clean(s, d)
        else:
            shutil.copy2(s, d)


def capture_echo(
    slug: str,
    output_name: str,
    description: str = None,
    actor_email: str = 'Kotodama Admin',
) -> str:
    project_root = str(Path(__file__).resolve().parent.parent)
    instances_dir = os.path.join(project_root, os.environ.get('INSTANCES_DIR', 'instances'))
    forge_dir = os.path.join(project_root, 'templates_forge')

    if not VALID_NAME.match(output_name):
        raise ValueError(f"Invalid output name '{output_name}'. Use lowercase letters, digits, hyphens/underscores.")

    instance_path = os.path.join(instances_dir, slug)
    if not os.path.isdir(instance_path):
        raise FileNotFoundError(f"Instance not found: {instance_path}")

    output_path = os.path.join(forge_dir, output_name)
    if os.path.exists(output_path):
        raise FileExistsError(
            f"Target archetype already exists: {output_path}. "
            "Choose a different --output-name or remove it first."
        )

    print(f"\n{'='*60}")
    print(f"  Capture Echo: {slug} → templates_forge/{output_name}")
    print(f"{'='*60}")

    # Copy templates/
    src_templates = os.path.join(instance_path, 'templates')
    if os.path.isdir(src_templates):
        _copy_clean(src_templates, os.path.join(output_path, 'templates'))
        print(f"  [copy]   templates/ copied")
    else:
        os.makedirs(os.path.join(output_path, 'templates'), exist_ok=True)
        print(f"  [copy]   No templates/ in instance — created empty directory")

    # Copy static/
    src_static = os.path.join(instance_path, 'static')
    if os.path.isdir(src_static):
        _copy_clean(src_static, os.path.join(output_path, 'static'))
        print(f"  [copy]   static/ copied")

    # Build config.json
    # Start from the source archetype's config if we can trace it
    source_config = {}
    try:
        from database import open_platform_db
        db = open_platform_db()
        row = db.execute("SELECT * FROM tenants WHERE slug = ?", (slug,)).fetchone()
        db.close()
        if row:
            from shared_backend.services.tenant_service import get_tenant_config
            source_config = get_tenant_config(dict(row))
            source_archetype = dict(row).get('business_type', 'base')
    except Exception:
        source_archetype = 'base'

    # Merge with original archetype config if available
    original_forge_config = {}
    src_config_path = os.path.join(forge_dir, source_archetype, 'config.json')
    if os.path.exists(src_config_path):
        with open(src_config_path) as f:
            original_forge_config = json.load(f)

    new_config = {
        **original_forge_config,
        'archetype': output_name,
        'display_name': output_name.replace('_', ' ').replace('-', ' ').title(),
        'description': description or f"Captured from active vessel '{slug}' on {datetime.utcnow().strftime('%Y-%m-%d')}",
        'captured_from': slug,
        'captured_at': datetime.utcnow().isoformat(),
        'version': '1.0.0',
    }
    if source_config:
        new_config['default_config'] = source_config

    config_path = os.path.join(output_path, 'config.json')
    with open(config_path, 'w') as f:
        json.dump(new_config, f, indent=2)
    print(f"  [config] config.json written")

    # Audit log
    try:
        from shared_backend.services.superuser_service import log_platform_audit
        log_platform_audit(
            actor_email=actor_email,
            action='capture_echo',
            tenant_slug=slug,
            details=f'Captured to templates_forge/{output_name}',
        )
        print(f"  [audit]  Logged to platform audit trail")
    except Exception as exc:
        print(f"  [audit]  WARNING: Could not write audit log ({exc})")

    print(f"\n  Capture Echo complete → templates_forge/{output_name}/")
    print(f"{'='*60}\n")
    return output_path


def main():
    parser = argparse.ArgumentParser(description='Capture Echo: freeze a vessel back to templates_forge/')
    parser.add_argument('--slug', required=True, help='Source vessel slug')
    parser.add_argument('--output-name', required=True,
                        help='New archetype name in templates_forge/ (e.g. bigyes_v2)')
    parser.add_argument('--description', default=None, help='Optional description for config.json')
    args = parser.parse_args()

    try:
        capture_echo(
            slug=args.slug,
            output_name=args.output_name,
            description=args.description,
        )
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"\n[ERROR] {exc}")
        sys.exit(1)


if __name__ == '__main__':
    main()
