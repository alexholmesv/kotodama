#!/usr/bin/env python3
"""Set a vessel's superadmin_emails list in its Runes config.

Per-vessel superadmin emails are unioned at read time with the legacy
hardcoded _SUPERADMIN_EMAILS set in vessel_engine/context.py (BigYes's 3
existing accounts) -- see get_superadmin_emails()/is_superadmin_email()
there. This script only touches the per-vessel configured list; it never
modifies the hardcoded BigYes set.

Usage:
  python scripts/set_superadmin_emails.py improvazilla admin@improvazilla.com
  python scripts/set_superadmin_emails.py improvazilla admin@improvazilla.com another@improvazilla.com
  python scripts/set_superadmin_emails.py improvazilla --show   # print current list, no changes
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

from database import open_platform_db  # noqa: E402
from shared_backend.services.tenant_service import (  # noqa: E402
    get_tenant_config,
    update_tenant_config,
)


def set_superadmin_emails(vessel_slug: str, emails: list[str]):
    db = open_platform_db()
    vessel = db.execute(
        "SELECT * FROM vessels WHERE vessel_slug = ?",
        (vessel_slug,)
    ).fetchone()
    db.close()

    if not vessel:
        raise ValueError(f"Vessel not found: {vessel_slug}")

    tenant = dict(vessel)
    config = get_tenant_config(tenant)
    current = set(config.get("superadmin_emails") or [])
    merged = sorted(current | set(emails))

    print(f"Vessel: {vessel_slug}")
    print(f"  Current superadmin_emails: {sorted(current)}")
    print(f"  New superadmin_emails:     {merged}")

    update_tenant_config(vessel_slug, {"superadmin_emails": merged})
    print(f"\n✓ superadmin_emails updated for {vessel_slug}")


def show_superadmin_emails(vessel_slug: str):
    db = open_platform_db()
    vessel = db.execute(
        "SELECT * FROM vessels WHERE vessel_slug = ?",
        (vessel_slug,)
    ).fetchone()
    db.close()

    if not vessel:
        raise ValueError(f"Vessel not found: {vessel_slug}")

    tenant = dict(vessel)
    config = get_tenant_config(tenant)
    print(f"Vessel: {vessel_slug}")
    print(f"  Configured superadmin_emails: {config.get('superadmin_emails') or []}")
    print(f"  (unioned at runtime with the legacy hardcoded BigYes set in "
          f"vessel_engine/context.py)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    vessel_slug = sys.argv[1]

    try:
        if "--show" in sys.argv:
            show_superadmin_emails(vessel_slug)
        else:
            emails = [a for a in sys.argv[2:] if not a.startswith("--")]
            if not emails:
                print("No emails given. Pass at least one email, or use --show.", file=sys.stderr)
                sys.exit(1)
            set_superadmin_emails(vessel_slug, emails)
    except ValueError as e:
        print(f"✗ {e}", file=sys.stderr)
        sys.exit(1)
