"""vessel_engine/password_reset.py — shared reset-link helpers.

Two ways to get a reset link exist:
  * public  — a member types their email at /forgot-password (every vessel except those below)
  * manual  — a Stage Manager presses "Send reset link" on the person's Edit panel

Vessels whose archetype is in MANUAL_RESET_ARCHETYPES have NO public route (it answers 404):
small, closed groups where a lost password is a message to the Stage Manager, never an open form.
The emailed link always goes to the address on file; the Stage Manager never sees the link.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

MANUAL_RESET_ARCHETYPES = {'performing_arts_school'}   # Improvazilla
PUBLIC_RESET_TTL_MINUTES = 30
MANUAL_RESET_TTL_MINUTES = 24 * 60   # arrives via a message chain, so give a day to open it


def manual_reset_only(tenant) -> bool:
    """True when this vessel has no public forgot-password route."""
    return bool(tenant) and tenant.get('elemental_affinity') in MANUAL_RESET_ARCHETYPES


def issue_reset_token(person_id, ttl_minutes: int) -> str:
    """Store the hashed one-time token on the person and return the RAW token (for the link only).

    Issuing a new token replaces any earlier one, so older links stop working.
    """
    from database import execute
    raw = secrets.token_urlsafe(32)
    expiry = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')
    execute("UPDATE persons SET reset_token = ?, reset_token_expiry = ? WHERE id = ?",
            (hashlib.sha256(raw.encode()).hexdigest(), expiry, person_id))
    return raw


def mask_email(email: str) -> str:
    """j***@gmail.com — enough for the Stage Manager to spot a wrong address, not to harvest it."""
    local, _, domain = (email or '').partition('@')
    return f"{local[:1]}***@{domain}" if domain else '***'
