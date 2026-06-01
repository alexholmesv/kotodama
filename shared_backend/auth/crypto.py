import os
from cryptography.fernet import Fernet, InvalidToken


def _get_cipher() -> Fernet:
    key = os.environ.get('KOTODAMA_SECRET_RUNES', '').strip()
    if not key:
        raise RuntimeError(
            "KOTODAMA_SECRET_RUNES is not set. Run: python scripts/generate_keys.py"
        )
    return Fernet(key.encode())


def encrypt_config(plaintext: str) -> str:
    """AES-256 Fernet encrypt a config JSON string for at-rest storage."""
    return _get_cipher().encrypt(plaintext.encode()).decode()


def decrypt_config(token: str) -> str:
    """Decrypt a Fernet-encrypted config token back to plaintext JSON."""
    try:
        return _get_cipher().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Config decryption failed — invalid token or mismatched key.") from exc


def generate_key() -> str:
    """Return a new Fernet key string for use in KOTODAMA_SECRET_RUNES."""
    return Fernet.generate_key().decode()
