"""Inbox notice for a student who has become eligible for a showcase (no email, decided 2026-11-19)."""
from vessel_engine.db import _db, _p
from vessel_engine.db.comms import send_inbox_message
from database import fetch_one
from shared_backend.services.tenant_service import get_tenant_config

FALLBACK_SENDER = "showcases@noreply.invalid"
SENDER_NAME = "Stage Manager"
SUBJECT = "You can sign up for the {unit} showcase"
BODY = ("You have attended enough sessions of {unit} to be eligible for its showcase. "
        "Open your dashboard to sign up. You can withdraw until sign-ups close.")


def notify_eligible(tenant: dict, client_id: str, unit: dict) -> bool:
    """Send the eligibility message to the student's inbox. False when they have no email."""
    row = fetch_one(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (client_id,), db=_db(tenant))
    email = ((row or {}).get("email") or "").strip()
    if not email:
        return False
    admins = sorted(get_tenant_config(tenant).get("superadmin_emails") or [])
    send_inbox_message(tenant, admins[0] if admins else FALLBACK_SENDER, SENDER_NAME, email,
                       SUBJECT.format(unit=unit["name"]), BODY.format(unit=unit["name"]))
    return True
