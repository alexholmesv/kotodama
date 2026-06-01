import os
import logging

log = logging.getLogger(__name__)

_FROM_ADDRESS = os.environ.get('RESEND_FROM_ADDRESS', 'Kotodama <noreply@kotodamaapp.com>')


def _get_client():
    import resend
    key = os.environ.get('RESEND_API_KEY', '').strip()
    if not key:
        return None
    resend.api_key = key
    return resend


def _send(to: str, subject: str, html: str) -> bool:
    """
    Dispatch via Resend if API key is present; log to console in dev mode.
    Returns True on success, False on failure.
    """
    client = _get_client()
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

def send_welcome_email(to_email: str, full_name: str, tenant_name: str) -> bool:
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
    return _send(to_email, subject, html)


def send_owner_invite(
    to_email: str,
    full_name: str,
    tenant_name: str,
    temp_password: str,
    login_url: str,
) -> bool:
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
    return _send(to_email, subject, html)


def send_suspension_notice(to_email: str, full_name: str, tenant_name: str, reason: str) -> bool:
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
    return _send(to_email, subject, html)


def send_billing_notification(to_email: str, full_name: str, tenant_name: str, amount: float, description: str) -> bool:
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
    return _send(to_email, subject, html)
