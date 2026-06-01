"""
Run this once to generate required cryptographic keys for your .env file.
Usage: python scripts/generate_keys.py
"""
import os
import secrets
from cryptography.fernet import Fernet


def main():
    fernet_key = Fernet.generate_key().decode()
    flask_secret = secrets.token_hex(32)

    env_path = os.path.join(os.path.dirname(__file__), '..', '.env')
    env_path = os.path.normpath(env_path)

    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            content = f.read()

        updated = False
        if 'KOTODAMA_SECRET_RUNES=run_generate_keys_script' in content or 'KOTODAMA_SECRET_RUNES=' not in content:
            content = _set_env_var(content, 'KOTODAMA_SECRET_RUNES', fernet_key)
            updated = True
        if 'SECRET_KEY=change_me' in content:
            content = _set_env_var(content, 'SECRET_KEY', flask_secret)
            updated = True

        if updated:
            with open(env_path, 'w') as f:
                f.write(content)
            print(f"[generate_keys] Updated {env_path} with new keys.")
        else:
            print("[generate_keys] Keys already set in .env — no changes made.")
    else:
        print("[generate_keys] No .env found. Printing values to set manually:\n")
        print(f"SECRET_KEY={flask_secret}")
        print(f"KOTODAMA_SECRET_RUNES={fernet_key}")

    print("\n[generate_keys] Done.")


def _set_env_var(content: str, key: str, value: str) -> str:
    lines = content.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith(f'{key}='):
            lines[i] = f'{key}={value}\n'
            return ''.join(lines)
    return content + f'\n{key}={value}\n'


if __name__ == '__main__':
    main()
