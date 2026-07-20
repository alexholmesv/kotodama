#!/usr/bin/env python3
"""Enable a feature module on a vessel and run setup.

When enabling a module on a vessel:
  1. Reads the module's DEFAULT_CONFIG
  2. Merges it into the vessel's Runes
  3. Runs the module's run_migrations(tenant) to set up schema
  4. Re-compiles i18n via babel_sync.sh (if translations exist)

Usage:
  python scripts/enable_module.py bigyes messaging
  python scripts/enable_module.py rayfitness challenges
"""
import os
import sys
import subprocess
from pathlib import Path

# Root-level modules (database, shared_backend) aren't importable otherwise —
# `python scripts/enable_module.py` only puts scripts/ on sys.path, not the
# project root. Matches the convention in provision_new_instance.py etc.
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)

# KOTODAMA_SECRET_RUNES (and other config) lives in .env, loaded automatically
# by app.py for the server process — this script runs standalone, so it must
# load .env itself before touching encrypted Runes. Matches the convention in
# migrate_bigyes_dojodesk.py / scrape_bigyes.py.
from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

from database import open_platform_db  # noqa: E402
from shared_backend.services.tenant_service import (  # noqa: E402
    get_tenant_config,
    update_tenant_config,
)


def enable_module(vessel_slug: str, module_id: str, dry_run: bool = False):
    """Enable a module for a vessel.

    Args:
        vessel_slug: vessel identifier (e.g. 'bigyes')
        module_id: module identifier (e.g. 'messaging')
        dry_run: if True, show what would happen but don't commit

    Raises:
        ValueError: if vessel or module not found
        ImportError: if module cannot be imported
    """
    # Load vessel
    db = open_platform_db()
    vessel = db.execute(
        "SELECT * FROM vessels WHERE vessel_slug = ?",
        (vessel_slug,)
    ).fetchone()
    db.close()

    if not vessel:
        raise ValueError(f"Vessel not found: {vessel_slug}")

    # Load module
    try:
        module = __import__(
            f"vessel_engine.modules.{module_id}",
            fromlist=[module_id]
        )
    except ImportError as e:
        raise ImportError(f"Module not found: {module_id}") from e

    if not hasattr(module, "DEFAULT_CONFIG"):
        raise ValueError(f"Module missing DEFAULT_CONFIG: {module_id}")

    if not hasattr(module, "run_migrations"):
        raise ValueError(f"Module missing run_migrations function: {module_id}")

    # Prepare tenant dict
    tenant = dict(vessel)
    config = get_tenant_config(tenant)

    # Merge module config into vessel Runes
    if "features" not in config:
        config["features"] = {}
    config["features"][module_id] = True

    # Merge module-specific settings
    for key, value in module.DEFAULT_CONFIG.items():
        if key not in config:
            config[key] = value

    if dry_run:
        print(f"[DRY RUN] Would enable module '{module_id}' on vessel '{vessel_slug}'")
        print(f"  Config updates: {module.DEFAULT_CONFIG}")
        return

    # Persist config
    print(f"Updating Runes for {vessel_slug}...")
    update_tenant_config(vessel_slug, config)
    print(f"✓ Module '{module_id}' enabled in Runes")

    # Run migrations — run_migrations() calls get_tenant_db(), which caches
    # connections on Flask's request-scoped `g` object (database.py). This
    # script has no request in flight, so push the app's own context for the
    # duration of the call — same pattern tests/conftest.py uses for the
    # flask_app fixture. Reuses the app.py singleton rather than building a
    # second Flask app.
    print(f"Running migrations for {module_id}...")
    from app import app as _flask_app
    with _flask_app.app_context():
        module.run_migrations(tenant)
    print(f"✓ Migrations complete")

    # Recompile translations
    babel_script = Path(__file__).parent / "compile_translations.sh"
    if babel_script.exists():
        print(f"Recompiling translations for {vessel_slug}...")
        result = subprocess.run(
            [str(babel_script), vessel_slug, "all"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print(f"✓ Translations compiled")
        else:
            print(f"⚠ Translation compilation failed (non-fatal):\n{result.stderr[:200]}")
    else:
        print(f"⚠ compile_translations.sh not found (skipped)")

    print(f"\n✓ Module '{module_id}' is now enabled on {vessel_slug}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    vessel_slug = sys.argv[1]
    module_id = sys.argv[2]
    dry_run = "--dry-run" in sys.argv

    try:
        enable_module(vessel_slug, module_id, dry_run=dry_run)
    except (ValueError, ImportError) as e:
        print(f"✗ {e}", file=sys.stderr)
        sys.exit(1)
