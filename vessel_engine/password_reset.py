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


# --- the email itself -------------------------------------------------------------------------
# A vessel may ship email/templates/password_reset.html (Tailwind, inlined by vessel_email). When it
# does, the reset email uses it and the copy below, in the vessel's own voice. Vessels without one
# fall back to the generic engine email. House rule (Alex, 2026-11-23): every Improvazilla email is
# Improvazilla-styled AND written in improv voice.
RESET_SUBJECT = "A new key to the Improvazilla stage"
RESET_HEADLINE = "Lost your keys?"
RESET_BUTTON = "Set my password"
RESET_INTRO = [
    "Your Stage Manager just opened the stage door for you. No scene is lost, only a password.",
    "Press the button and pick one only you know: at least 8 characters, with letters and numbers. Yes, and… you're back in the scene.",
]
RESET_OUTRO = [
    "The door stays open for {hours} hours, and the key works once. After that, ask your Stage Manager to call another take.",
    "Didn't expect this? No worries. Nothing changes unless you press the button.",
]
RESET_FALLBACK = "If the button won't budge, paste this into your browser:"
RESET_FOOTER = "Only a Stage Manager can send this."


def send_reset_email(tenant: dict, person: dict, reset_url: str, ttl_minutes: int, vessel_config=None) -> bool:
    """Email the reset link: in the vessel's own style and voice when it has a template, else generic.

    Returns True when the email went out (or dev mode swallowed it), False on a transport error.
    """
    from shared_backend.services import email_service
    from shared_backend.services.vessel_email import VesselEmailError, render_vessel_email
    brand = tenant.get('name') or tenant.get('vessel_slug') or 'Your School'
    hours = max(1, round(ttl_minutes / 60))
    try:
        html = render_vessel_email(tenant, 'password_reset.html', {
            'brand': brand, 'headline': RESET_HEADLINE, 'student_name': person.get('full_name') or 'there',
            'intro': RESET_INTRO, 'button': RESET_BUTTON, 'reset_url': reset_url,
            'outro': [t.format(hours=hours) for t in RESET_OUTRO], 'fallback': RESET_FALLBACK, 'footer': RESET_FOOTER})
    except VesselEmailError:
        return email_service.send_password_reset_email(
            to_email=person['email'], full_name=person['full_name'], tenant_name=brand,
            reset_url=reset_url, expiry_minutes=ttl_minutes, vessel_config=vessel_config)
    return bool(email_service.send_vessel_email(person['email'], RESET_SUBJECT, html, vessel_config))
