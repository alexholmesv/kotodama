#!/usr/bin/env python3
"""Copy a vessel's config.json settings into its stored Runes.

The engine reads Runes (encrypted in the platform DB), not the vessel's config.json.
This script merges two parts of `<INSTANCES_DIR>/<slug>/config.json` into the Runes:
  - `default_config.features`: each flag listed there is set (others are kept)
  - `belt_ranks`: validated, then replaces the Runes grade list
  - `archetype_templates` (true/false): whether the archetype's shared templates fill pages the
    vessel has not built (false: such a page answers 404 instead of showing an unstyled screen)
  - `allow_multilang` (true/false): whether the language switcher shows (the languages offered are
    the compiled catalogs in `<slug>/translations/`)
Nothing else in the Runes is touched (API keys, languages, superadmin emails stay).
Run with --dry-run first: it prints what would change and writes nothing.

Usage:
  python scripts/apply_vessel_runes.py dojodesk --dry-run
  python scripts/apply_vessel_runes.py dojodesk
"""
import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)

# Standalone run: load .env (KOTODAMA_SECRET_RUNES) like enable_module.py does.
from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

from database import open_platform_db  # noqa: E402
from shared_backend.services.tenant_service import (  # noqa: E402
    get_tenant_config,
    update_tenant_config,
)
from vessel_engine.belt_ranks import RUNES_KEY, validate_belt_ranks  # noqa: E402
from vessel_engine.renderer import ARCHETYPE_TEMPLATES_KEY  # noqa: E402

# On/off Runes copied from config.json when set there, with the value the engine assumes when absent.
SWITCH_DEFAULTS = {ARCHETYPE_TEMPLATES_KEY: True, 'allow_multilang': False}


def load_vessel_config(slug: str) -> dict:
    """Read `<INSTANCES_DIR>/<slug>/config.json`.

    Raises:
        FileNotFoundError: the vessel has no config.json.
        ValueError: the file is not valid JSON.
    """
    path = os.path.join(os.environ.get('INSTANCES_DIR', 'instances'), slug, 'config.json')
    with open(path, encoding='utf-8') as handle:
        try:
            return json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path} is not valid JSON: {exc}") from exc


def build_updates(current: dict, vessel_config: dict) -> dict:
    """Return the Runes keys to write: merged features and the validated grade list."""
    updates = {}
    wanted = vessel_config.get('default_config', {}).get('features', {})
    if wanted:
        updates['features'] = {**current.get('features', {}), **wanted}
    if vessel_config.get(RUNES_KEY):
        updates[RUNES_KEY] = validate_belt_ranks(vessel_config[RUNES_KEY])
    for key in SWITCH_DEFAULTS:
        if isinstance(vessel_config.get(key), bool):
            updates[key] = vessel_config[key]
    return updates


def describe_changes(current: dict, updates: dict) -> list[str]:
    """One line per feature flag or grade list change, for the dry-run report."""
    lines = []
    old_features = current.get('features', {})
    for key, value in updates.get('features', {}).items():
        if old_features.get(key) != value:
            lines.append(f"feature {key}: {old_features.get(key)} -> {value}")
    if RUNES_KEY in updates and current.get(RUNES_KEY) != updates[RUNES_KEY]:
        ids = ', '.join(r['id'] for r in updates[RUNES_KEY])
        lines.append(f"{RUNES_KEY}: {len(updates[RUNES_KEY])} ranks ({ids})")
    for key, default in SWITCH_DEFAULTS.items():
        if key in updates and current.get(key, default) != updates[key]:
            lines.append(f"{key}: {current.get(key, default)} -> {updates[key]}")
    return lines


def apply_vessel_runes(slug: str, dry_run: bool = False) -> list[str]:
    """Merge the vessel's config.json settings into its Runes.

    Returns:
        list[str]: the changes (made, or that would be made on a dry run).

    Raises:
        ValueError: unknown vessel, or invalid config.json / grade list.
    """
    db = open_platform_db()
    try:
        row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone()
    finally:
        db.close()
    if not row:
        raise ValueError(f"Vessel '{slug}' not found.")
    current = get_tenant_config(dict(row))
    updates = build_updates(current, load_vessel_config(slug))
    changes = describe_changes(current, updates)
    if changes and not dry_run:
        update_tenant_config(slug, updates)
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('slug', help='vessel slug, e.g. dojodesk')
    parser.add_argument('--dry-run', action='store_true', help='show changes, write nothing')
    args = parser.parse_args()
    changes = apply_vessel_runes(args.slug, dry_run=args.dry_run)
    label = 'Would change' if args.dry_run else 'Changed'
    print(f"{label} ({len(changes)}):" if changes else "Runes already match config.json.")
    for line in changes:
        print(f"  {line}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
