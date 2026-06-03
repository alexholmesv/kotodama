import os
import logging

log = logging.getLogger(__name__)

_FROM_ADDRESS = os.environ.get('RESEND_FROM_ADDRESS', 'Kotodama <noreply@kotodamaapp.com>')


def get_resend(vessel_config: dict | None = None):
    """Return an initialised resend module, or None if no API key is available.

    Key resolution order:
      1. vessel_config['api_keys']['resend_api_key']  — per-vessel Runes
      2. RESEND_API_KEY environment variable           — platform .env fallback

    Args:
        vessel_config: Decrypted vessel config dict (from get_tenant_config).
                       Pass None or omit when calling from a non-vessel context
                       (e.g. Scrying Pool admin emails).

    Returns:
        The initialised resend module, or None if no key is found.
    """
    import resend
    key = None

    # 1 — Per-vessel Runes (takes precedence so each vessel can use its own key)
    if vessel_config is not None:
        from shared_backend.services.tenant_service import get_vessel_api_key
        key = get_vessel_api_key(vessel_config, 'resend_api_key', 'RESEND_API_KEY')

    # 2 — Platform-level fallback
    if not key:
        key = os.environ.get('RESEND_API_KEY', '').strip()

    if not key:
        return None

    resend.api_key = key
    return resend


def _send(to: str, subject: str, html: str, vessel_config: dict | None = None) -> bool:
    """Dispatch via Resend if an API key is present; log to console in dev mode.

    Args:
        to:            Recipient email address.
        subject:       Email subject line.
        html:          HTML email body.
        vessel_config: Decrypted vessel config used for per-vessel Runes key lookup.

    Returns:
        True on success or when running without a key (dev mode), False on error.
    """
    client = get_resend(vessel_config)
    if not client:
        log.info("[email_service DEV] To: %s | Subject: %s", to, subject)
        log.info("[email_service DEV] Body preview: %s", html[:200])
        return True

    try:
        client.Emails.send({
            "from": _FROM_ADDRESS,
            "to": [to],
            "subject": subject,
            "html": html,
        })
        log.info("[email_service] Sent '%s' to %s", subject, to)
        return True
    except Exception as exc:
        log.error("[email_service] Failed sending to %s: %s", to, exc)
        return False


# ---------------------------------------------------------------------------
# Transactional email templates
# ---------------------------------------------------------------------------

def send_welcome_email(
    to_email: str,
    full_name: str,
    tenant_name: str,
    vessel_config: dict | None = None,
) -> bool:
    """Send a welcome email to a newly activated member.

    Args:
        to_email:      Recipient address.
        full_name:     Member's display name.
        tenant_name:   Human-readable vessel name.
        vessel_config: Decrypted vessel config for Runes key resolution.
    """
    subject = f"Welcome to {tenant_name}"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #1e1e2e;">Welcome, {full_name}!</h2>
      <p>Your account on <strong>{tenant_name}</strong> has been activated.</p>
      <p>You can now log in with your credentials.</p>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">This message was sent by {tenant_name}.</p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_owner_invite(
    to_email: str,
    full_name: str,
    tenant_name: str,
    temp_password: str,
    login_url: str,
    vessel_config: dict | None = None,
) -> bool:
    """Send provisional owner credentials to a newly summoned vessel owner.

    Args:
        to_email:      Recipient address.
        full_name:     Owner's display name.
        tenant_name:   Human-readable vessel name.
        temp_password: One-time password to be changed on first login.
        login_url:     Direct login URL for the vessel.
        vessel_config: Decrypted vessel config for Runes key resolution.
    """
    subject = f"Your owner account for {tenant_name} is ready"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #1e1e2e;">Hello, {full_name}</h2>
      <p>Your owner account for <strong>{tenant_name}</strong> has been provisioned.</p>
      <table style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px;
                    padding: 16px 20px; margin: 20px 0; width: 100%;">
        <tr>
          <td style="color: #6b7280; font-size: 13px; padding: 4px 0;">Login URL</td>
          <td style="font-size: 13px; padding: 4px 0;">{login_url}</td>
        </tr>
        <tr>
          <td style="color: #6b7280; font-size: 13px; padding: 4px 0;">Email</td>
          <td style="font-size: 13px; padding: 4px 0;">{to_email}</td>
        </tr>
        <tr>
          <td style="color: #6b7280; font-size: 13px; padding: 4px 0;">Temporary Password</td>
          <td style="font-size: 13px; padding: 4px 0; font-family: monospace; font-weight: bold;">{temp_password}</td>
        </tr>
      </table>
      <p style="color: #dc2626; font-size: 13px;">⚠ Change your password immediately after first login.</p>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">Sent by the Kotodama platform administrator.</p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_suspension_notice(
    to_email: str,
    full_name: str,
    tenant_name: str,
    reason: str,
    vessel_config: dict | None = None,
) -> bool:
    """Notify a member that their account has been suspended.

    Args:
        to_email:      Recipient address.
        full_name:     Member's display name.
        tenant_name:   Human-readable vessel name.
        reason:        Human-readable suspension reason.
        vessel_config: Decrypted vessel config for Runes key resolution.
    """
    subject = f"Important notice regarding your {tenant_name} account"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #dc2626;">Account Notice — {tenant_name}</h2>
      <p>Hello {full_name},</p>
      <p>Your access to <strong>{tenant_name}</strong> has been temporarily suspended.</p>
      <p style="background: #fef2f2; border: 1px solid #fecaca; border-radius: 6px;
                 padding: 12px 16px; color: #7f1d1d; font-size: 13px;">
        Reason: {reason}
      </p>
      <p>If you believe this is an error, please contact your administrator.</p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_billing_notification(
    to_email: str,
    full_name: str,
    tenant_name: str,
    amount: float,
    description: str,
    vessel_config: dict | None = None,
) -> bool:
    """Confirm a recorded payment (Manifestation) to the payer.

    Args:
        to_email:      Recipient address.
        full_name:     Payer's display name.
        tenant_name:   Human-readable vessel name.
        amount:        Payment amount in the vessel's local currency.
        description:   Short payment description shown in the email.
        vessel_config: Decrypted vessel config for Runes key resolution.
    """
    subject = f"Payment received — {tenant_name}"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #1e1e2e;">Payment Confirmation</h2>
      <p>Hello {full_name},</p>
      <p>We've recorded the following payment for your account at <strong>{tenant_name}</strong>:</p>
      <table style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px;
                    padding: 16px 20px; margin: 20px 0; width: 100%;">
        <tr>
          <td style="color: #6b7280; font-size: 13px; padding: 4px 0;">Description</td>
          <td style="font-size: 13px; padding: 4px 0;">{description}</td>
        </tr>
        <tr>
          <td style="color: #6b7280; font-size: 13px; padding: 4px 0;">Amount</td>
          <td style="font-size: 13px; font-weight: bold; padding: 4px 0;">${amount:.2f}</td>
        </tr>
      </table>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">This message was sent by {tenant_name}.</p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)
