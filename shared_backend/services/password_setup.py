"""One-time set-password links: the only way a credential is ever created for an owner.

No staff member, including KamiSama, ever sees or chooses a password. The raw token
exists only in the emailed link; the platform stores its SHA-256 hash and an expiry.
The existing /reset-password/<token> route consumes it.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt

TOKEN_BYTES = 32
BCRYPT_ROUNDS = 12
UNUSABLE_PASSWORD_BYTES = 32
MINUTES_PER_HOUR = 60
INVITE_TTL_HOURS = 72
INVITE_TTL_MINUTES = INVITE_TTL_HOURS * MINUTES_PER_HOUR
EXPIRY_FORMAT = '%Y-%m-%dT%H:%M:%SZ'


def unusable_password_hash() -> str:
    """Return a bcrypt hash of a random secret nobody knows (account locked until link used)."""
    secret = secrets.token_urlsafe(UNUSABLE_PASSWORD_BYTES)
    return bcrypt.hashpw(secret.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest stored in place of the raw token."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def issue_setup_token(db, person_id: str, ttl_minutes: int = INVITE_TTL_MINUTES) -> str:
    """Store a fresh hashed token with expiry for a person and return the raw token.

    The caller owns the transaction (commit/close). Replaces any earlier token, so
    only the newest link works.
    """
    raw_token = secrets.token_urlsafe(TOKEN_BYTES)
    expiry = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).strftime(EXPIRY_FORMAT)
    db.execute(
        "UPDATE persons SET reset_token = ?, reset_token_expiry = ? WHERE id = ?",
        (hash_token(raw_token), expiry, person_id),
    )
    return raw_token
