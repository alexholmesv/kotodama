"""AES-256 Fernet encryption for at-rest config (Runes) storage.

Functions handle symmetric encryption/decryption of vessel Runes (config settings)
using a key derived from KOTODAMA_SECRET_RUNES environment variable.
"""
import os
from cryptography.fernet import Fernet, InvalidToken


def _get_cipher() -> Fernet:
    """Get Fernet cipher instance from KOTODAMA_SECRET_RUNES environment variable.

    Raises:
        RuntimeError: if KOTODAMA_SECRET_RUNES is not set or empty

    Returns:
        Fernet cipher instance
    """
    key = os.environ.get('KOTODAMA_SECRET_RUNES', '').strip()
    if not key:
        raise RuntimeError(
            "KOTODAMA_SECRET_RUNES is not set. Run: python scripts/generate_keys.py"
        )
    return Fernet(key.encode())


def encrypt_config(plaintext: str) -> str:
    """AES-256 Fernet encrypt a config JSON string for at-rest storage.

    Args:
        plaintext: JSON string (from vessel Runes)

    Returns:
        Fernet token (base64-encoded encrypted bytes)
    """
    return _get_cipher().encrypt(plaintext.encode()).decode()


def decrypt_config(token: str) -> str:
    """Decrypt a Fernet-encrypted config token back to plaintext JSON.

    Args:
        token: Fernet token (base64-encoded encrypted bytes)

    Returns:
        Decrypted plaintext JSON string

    Raises:
        ValueError: if token is invalid or key doesn't match
    """
    try:
        return _get_cipher().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Config decryption failed — invalid token or mismatched key.") from exc


def generate_key() -> str:
    """Generate a new Fernet encryption key.

    Returns:
        Base64-encoded 256-bit key string (for use in KOTODAMA_SECRET_RUNES)
    """
    return Fernet.generate_key().decode()
