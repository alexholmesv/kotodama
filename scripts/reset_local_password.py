#!/usr/bin/env python3
"""Set a new password for an existing person in the LOCAL platform database.

Dev-only recovery tool for seeded/made-up accounts (e.g. admin@bigyes.com)
whose reset email can't be delivered. The password is typed at a hidden
prompt (Enter = DEV_DEFAULT_PASSWORD below) and only its bcrypt hash is
stored — it is never echoed or logged.

Refuses to run on Render (RENDER env var set). Touches one row in `persons`
(password_hash, and clears any pending reset token); nothing else.

Usage:
  python scripts/reset_local_password.py admin@bigyes.com
"""
import getpass
import os
import sys
from pathlib import Path

# Root-level modules (database) aren't importable otherwise — matches the
# convention in enable_module.py / provision_new_instance.py.
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)  # PLATFORM_DB_PATH defaults to the relative 'kotodama.db'

from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

import bcrypt  # noqa: E402
from database import open_platform_db  # noqa: E402

BCRYPT_ROUNDS = 12        # matches summon_vessel_owner() and settings.py
MIN_PASSWORD_LENGTH = 8
# Local-dev default for seeded/made-up accounts (user's choice, 2026-09-26).
# Used when Enter is pressed at the prompt. Never use this on a real account.
DEV_DEFAULT_PASSWORD = 'yesand123'


def _prompt_new_password() -> str:
    """Ask at a hidden prompt (Enter = DEV_DEFAULT_PASSWORD); confirm custom ones."""
    first = getpass.getpass('New password (Enter for the dev default): ')
    if not first:
        return DEV_DEFAULT_PASSWORD
    if len(first) < MIN_PASSWORD_LENGTH:
        sys.exit(f'Password must be at least {MIN_PASSWORD_LENGTH} characters.')
    if getpass.getpass('Repeat new password: ') != first:
        sys.exit('Passwords did not match. Nothing changed.')
    return first


def reset_password(email: str) -> None:
    """Replace the password hash for `email` in the local platform DB."""
    db = open_platform_db()
    try:
        person = db.execute(
            "SELECT id, full_name, role FROM persons WHERE email = ?", (email,)
        ).fetchone()
        if person is None:
            sys.exit(f"No person with email '{email}' in the local platform DB.")
        print(f"Resetting password for {person[1]} ({email}, role={person[2]}).")
        new_hash = bcrypt.hashpw(
            _prompt_new_password().encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
        ).decode()
        db.execute(
            "UPDATE persons SET password_hash = ?, reset_token = NULL, "
            "reset_token_expiry = NULL WHERE id = ?",
            (new_hash, person[0]),
        )
        db.commit()
    finally:
        db.close()
    print('Done. Sign in with the new password.')


if __name__ == '__main__':
    if os.environ.get('RENDER'):
        sys.exit('Refusing to run on Render — this is a local-dev tool only.')
    if len(sys.argv) != 2:
        sys.exit('Usage: python scripts/reset_local_password.py <email>')
    reset_password(sys.argv[1].strip())
