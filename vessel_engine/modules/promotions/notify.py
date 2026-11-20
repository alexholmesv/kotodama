"""Win notices for the random prize draw: an improv-voice email AND an inbox message.

The email is rendered from the vessel's own Tailwind template (`instances/<slug>/email/templates/promo_win.html`), never from engine defaults.

Notification never undoes a win: the points are already spent and the redemption recorded, so a
missing email address or a failing transport is logged and reported in the return value, never raised.
Copy is English for now; the Japanese version is task 17.7 (i18n).
"""
import logging

from database import fetch_one
from shared_backend.services import email_service
from shared_backend.services.vessel_email import render_vessel_email
from shared_backend.services.tenant_service import get_tenant_config
from vessel_engine.db import _db, _p
from vessel_engine.db.comms import send_inbox_message
from vessel_engine.modules.promotions.db import format_code

log = logging.getLogger(__name__)

FALLBACK_SENDER = "promotions@noreply.invalid"
SENDER_NAME = "The Prize Desk"
SUBJECT = "Yes, and... you won: {title}!"
HEADLINE = "The universe said YES, AND..."
INBOX_BODY = (
    "You pulled the lever of destiny and the scene partner of fate gave you: {title} ({badge}). "
    "It cost {cost} Yes-And points, which leaves you with {balance}. "
    "Your ticket code is {code}: show it to a Stage Manager to collect, or save and print the full ticket from Redeem points. "
    "Keep it as proof that you committed to the bit."
)
EMAIL_INTRO = ("You said yes to the draw, and the draw said yes right back.",)
EMAIL_OUTRO = (
    "Show this ticket to a Stage Manager to collect your prize, or save and print it from Redeem points. "
    "Keep it as proof that you committed to the bit.",
)
EMAIL_TEMPLATE = "promo_win.html"


def notify_win(tenant: dict, client_id: str, promotion: dict, balance: int, ticket: dict) -> dict:
    """Email and inbox-message the winner. Never raises.

    Args:
        tenant:     Vessel tenant dict.
        client_id:  The winning student.
        promotion:  The promotion dict returned by `redeem_random` (title, badge, cost).
        balance:    Points left after the draw.
        ticket:     The redemption dict returned by `redeem_random` (its `code` is shown to the student).

    Returns:
        {"inbox": bool, "email": bool}: whether each notice went out (False without an address or on error).
    """
    result = {"inbox": False, "email": False}
    row = fetch_one(f"SELECT email, full_name FROM {_p(tenant)}_clients WHERE id = ?", (client_id,), db=_db(tenant))
    email = ((row or {}).get("email") or "").strip()
    if not email:
        return result
    fields = {"title": promotion["title"], "badge": promotion["badge"], "cost": promotion["cost"], "balance": balance,
              "code": format_code(ticket["code"])}
    config = get_tenant_config(tenant)
    try:
        admins = sorted(config.get("superadmin_emails") or [])
        send_inbox_message(tenant, admins[0] if admins else FALLBACK_SENDER, SENDER_NAME, email,
                           SUBJECT.format(**fields), INBOX_BODY.format(**fields))
        result["inbox"] = True
    except Exception:
        log.exception("[promotions] inbox notice failed for client %s", client_id)
    try:
        html = render_vessel_email(tenant, EMAIL_TEMPLATE, {
            "brand": tenant.get("name") or "Your School", "headline": HEADLINE,
            "student_name": row.get("full_name") or "there", "intro": EMAIL_INTRO, "outro": EMAIL_OUTRO, **fields})
        result["email"] = bool(email_service.send_vessel_email(email, SUBJECT.format(**fields), html, config))
    except Exception:
        log.exception("[promotions] email notice failed for client %s", client_id)
    return result
