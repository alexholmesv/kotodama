"""Win notices for the random prize draw: an improv-voice email AND an inbox message.

The email is rendered from the vessel's own Tailwind template (`instances/<slug>/email/templates/promo_win.html`), never from engine defaults.

Notification never undoes a win: the points are already spent and the redemption recorded, so a
missing email address or a failing transport is logged and reported in the return value, never raised.
Copy goes through gettext, so a Japanese-locale student gets Japanese; msgids live in the vessel's translations.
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
EMAIL_TEMPLATE = "promo_win.html"


def _t(msgid: str, **kw) -> str:
    """Translate into the active request locale (the draw happens in the winner's own request); English outside one."""
    try:
        from flask_babel import gettext
        text = gettext(msgid, **kw)
    except Exception:
        text = msgid % kw if kw else msgid
    return text


def _copy(f: dict) -> dict:
    """Every user-facing string of the win notice, translated. Literal msgids so the extractor sees them."""
    return {
        "subject": _t("Yes, and... you won: %(title)s!", title=f["title"]),
        "headline": _t("The universe said YES, AND..."),
        "inbox_body": _t(
            "You pulled the lever of destiny and the scene partner of fate gave you: %(title)s (%(badge)s). "
            "It cost %(cost)s Yes-And points, which leaves you with %(balance)s. "
            "Your ticket code is %(code)s: show it to a Stage Manager to collect, or save and print the full ticket from Redeem points. "
            "Keep it as proof that you committed to the bit.",
            title=f["title"], badge=f["badge"], cost=f["cost"], balance=f["balance"], code=f["code"]),
        "intro": (_t("You said yes to the draw, and the draw said yes right back."),),
        "outro": (_t("Show this ticket to a Stage Manager to collect your prize, or save and print it from Redeem points. "
                     "Keep it as proof that you committed to the bit."),),
        "presents": _t("Studio Gokko presents"),
        "prize_label": _t("Your prize"),
        "ticket_label": _t("TICKET %(code)s", code=f["code"]),
        "cost_label": _t("%(cost)s Yes-And points", cost=f["cost"]),
        "spent": _t("spent"),
        "balance_label": _t("%(balance)s left", balance=f["balance"]),
    }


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
    copy = _copy(fields)
    try:
        admins = sorted(config.get("superadmin_emails") or [])
        send_inbox_message(tenant, admins[0] if admins else FALLBACK_SENDER, SENDER_NAME, email,
                           copy["subject"], copy["inbox_body"])
        result["inbox"] = True
    except Exception:
        log.exception("[promotions] inbox notice failed for client %s", client_id)
    try:
        brand = tenant.get("name") or "Your School"
        html = render_vessel_email(tenant, EMAIL_TEMPLATE, {
            "brand": brand, "greeting": _t("Hi %(name)s,", name=row.get("full_name") or _t("there")),
            "sent_by": _t("Sent by %(brand)s.", brand=brand), **copy, **fields})
        result["email"] = bool(email_service.send_vessel_email(email, copy["subject"], html, config))
    except Exception:
        log.exception("[promotions] email notice failed for client %s", client_id)
    return result
