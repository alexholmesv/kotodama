#!/usr/bin/env python3
"""Change a vessel's display name and/or public address. The slug and folders stay as they are.

The old <slug>.<BASE_DOMAIN> address keeps answering and, in production, redirects to the
custom domain (vessel_engine/canonical_host.py). Safe to run twice.

Usage (from the repo root; production: Render shell):
  python scripts/set_vessel_identity.py improvazilla --name ImprovazApp \
      --custom-domain improvazapp.kotodamaapp.com --dry-run
  python scripts/set_vessel_identity.py improvazilla --name ImprovazApp \
      --custom-domain improvazapp.kotodamaapp.com
  python scripts/set_vessel_identity.py improvazilla --custom-domain ""   # clear the domain
"""
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)
from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

from shared_backend.services.vessel_identity_service import set_vessel_identity  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Change a vessel's display name and/or public address.")
    parser.add_argument('slug')
    parser.add_argument('--name')
    parser.add_argument('--custom-domain', dest='custom_domain')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    if args.name is None and args.custom_domain is None:
        parser.error('give --name and/or --custom-domain')
    try:
        change = set_vessel_identity(args.slug, args.name, args.custom_domain, dry_run=args.dry_run)
    except ValueError as exc:
        print(f"Not changed: {exc}")
        return 1
    label = 'Would change' if args.dry_run else 'Changed'
    for key in ('name', 'custom_domain'):
        before, after = change['before'][key], change['after'][key]
        print(f"{label if before != after else 'Unchanged'} {key}: {before or '(none)'} -> {after or '(none)'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
