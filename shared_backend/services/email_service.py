import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

log = logging.getLogger(__name__)

_FROM_ADDRESS = os.environ.get('RESEND_FROM_ADDRESS', 'Kotodama <noreply@kotodamaapp.com>')


# ---------------------------------------------------------------------------
# SMTP transport — activated when SMTP_SERVER env var is present on Render.
# Each call opens and closes its own connection, keeping thread safety trivial.
# ---------------------------------------------------------------------------

def _smtp_config() -> dict | None:
    """Return SMTP credentials from env vars, or None if not configured.

    Expected Render env vars:
        SMTP_SERVER   — e.g. smtp.mailgun.org
        SMTP_PORT     — integer, e.g. 587 (STARTTLS) or 465 (SSL)
        SMTP_USERNAME — authentication login
        SMTP_PASSWORD — authentication secret

    Returns:
        dict with keys server/port/username/password, or None when absent.
    """
    server = os.environ.get('SMTP_SERVER', '').strip()
    if not server:
        return None
    return {
        'server':   server,
        'port':     int(os.environ.get('SMTP_PORT', 587)),
        'username': os.environ.get('SMTP_USERNAME', '').strip(),
        'password': os.environ.get('SMTP_PASSWORD', '').strip(),
    }


def _send_via_smtp(to: str, subject: str, html: str, cfg: dict) -> bool:
    """Dispatch a single email over SMTP with STARTTLS or SSL.

    Opens a fresh connection per call — inherently thread-safe.

    Args:
        to:      Recipient address.
        subject: Email subject line.
        html:    HTML body.
        cfg:     SMTP credentials dict from _smtp_config().

    Returns:
        True on success, False on transport error.
    """
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = _FROM_ADDRESS
    msg['To'] = to
    msg.attach(MIMEText(html, 'html', 'utf-8'))

    try:
        if cfg['port'] == 465:
            # Implicit SSL — wrap connection from the start
            with smtplib.SMTP_SSL(cfg['server'], cfg['port'], timeout=10) as smtp:
                smtp.login(cfg['username'], cfg['password'])
                smtp.sendmail(_FROM_ADDRESS, [to], msg.as_string())
        else:
            # STARTTLS upgrade (port 587 or 25)
            with smtplib.SMTP(cfg['server'], cfg['port'], timeout=10) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
                smtp.login(cfg['username'], cfg['password'])
                smtp.sendmail(_FROM_ADDRESS, [to], msg.as_string())
        log.info("[email_service SMTP] Sent '%s' to %s", subject, to)
        return True
    except Exception as exc:
        log.error("[email_service SMTP] Failed sending to %s: %s", to, exc)
        return False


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


def _resolve_recipient(to: str) -> str:
    """Redirect test / placeholder owner addresses to a real deliverable address.

    Any recipient listed in OWNER_EMAIL_ALIASES (comma-separated env var, or the
    hard-coded fallback list) is silently redirected to OWNER_REAL_EMAIL so that
    production email flows can be verified without needing a real mailbox for
    internal placeholder addresses like admin@bigyes.com.

    Args:
        to: Original recipient address from the calling code.

    Returns:
        The real deliverable address, or ``to`` unchanged if no alias matches.
    """
    real = os.environ.get('OWNER_REAL_EMAIL', 'niimai@hotmail.com').strip()

    # Build alias list from env (override) or hard-coded defaults
    alias_env = os.environ.get('OWNER_EMAIL_ALIASES', '').strip()
    aliases = {a.strip().lower() for a in alias_env.split(',') if a.strip()} if alias_env else {
        'admin@bigyes.com',
        'admin@bigyes.local',
    }

    if to.strip().lower() in aliases:
        log.info("[email_service] Redirecting owner alias %s → %s", to, real)
        return real

    return to


def _send(to: str, subject: str, html: str, vessel_config: dict | None = None) -> bool:
    """Dispatch a transactional email using the best available transport.

    Transport priority:
      1. SMTP  — when SMTP_SERVER env var is set (Render production SMTP pipeline).
      2. Resend — when a Resend API key is configured (per-vessel Runes or .env).
      3. Dev log — no-op that writes a preview to stdout (local development).

    Args:
        to:            Recipient email address.
        subject:       Email subject line.
        html:          HTML email body.
        vessel_config: Decrypted vessel config used for per-vessel Runes key lookup.

    Returns:
        True on success or when running without any key (dev mode), False on error.
    """
    # Resolve any owner-alias address to the real deliverable address
    to = _resolve_recipient(to)

    # 1 — SMTP path (Render env vars)
    smtp_cfg = _smtp_config()
    if smtp_cfg:
        return _send_via_smtp(to, subject, html, smtp_cfg)

    # 2 — Resend path (API key)
    client = get_resend(vessel_config)
    if client:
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

    # 3 — Dev mode: no transport configured
    log.info("[email_service DEV] To: %s | Subject: %s", to, subject)
    log.info("[email_service DEV] Body preview: %s", html[:200])
    return True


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


def send_payment_reminder_email(
    to_email: str,
    full_name: str,
    tenant_name: str,
    message_body: str = "",
    vessel_config: dict | None = None,
) -> bool:
    """Send a payment reminder to a member with an overdue/pending balance.

    Routes through the shared `_send()` transport (SMTP -> Resend -> dev-log)
    and the per-vessel Runes key lookup, exactly like every other
    transactional email in this module. Added 2026-10-29 to replace
    finance.py's own direct `resend.Emails.send()` call, which bypassed both
    the per-vessel key and the platform FROM address (it had a hardcoded
    "noreply@rayfitness.com" sender regardless of which vessel sent it).

    Args:
        to_email:      Recipient address.
        full_name:     Member's display name.
        tenant_name:   Human-readable vessel name.
        message_body:  Optional custom reminder text. Falls back to a
                       default friendly reminder when blank.
        vessel_config: Decrypted vessel config for Runes key resolution.

    Returns:
        True on success or dev-mode no-op, False on transport error.
    """
    first_name = full_name.split()[0] if full_name else "there"
    body = message_body.strip() or (
        f"Hi {first_name}, this is a friendly reminder that your membership "
        f"payment is due. Please contact us to arrange payment. Thank you!"
    )
    subject = f"Payment reminder — {tenant_name}"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <p>{body}</p>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">This message was sent by {tenant_name}.</p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_owner_invite(
    to_email: str,
    full_name: str,
    tenant_name: str,
    setup_url: str,
    expiry_hours: int,
    vessel_config: dict | None = None,
) -> bool:
    """Send a one-time set-password link to a vessel owner.

    No credential is ever included: the owner chooses their own password via
    the link, which works once and expires.

    Args:
        to_email:      Recipient address.
        full_name:     Owner's display name.
        tenant_name:   Human-readable vessel name.
        setup_url:     Fully-qualified one-time set-password URL.
        expiry_hours:  Link lifetime shown in the email (server enforces it).
        vessel_config: Decrypted vessel config for Runes key resolution.
    """
    subject = f"Set your password for {tenant_name}"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #1e1e2e;">Hello, {full_name}</h2>
      <p>Your owner account for <strong>{tenant_name}</strong> is ready.
         Choose your password with the button below.</p>
      <div style="text-align: center; margin: 28px 0;">
        <a href="{setup_url}"
           style="background: #4f46e5; color: #fff; text-decoration: none;
                  padding: 12px 28px; border-radius: 8px; font-weight: 600;
                  font-size: 14px; display: inline-block;">
          Set My Password
        </a>
      </div>
      <p style="color: #6b7280; font-size: 13px;">
        This link works once and expires in <strong>{expiry_hours} hours</strong>.
        Your sign-in email is {to_email}.
      </p>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">
        Never share this link. No one at Kotodama can see or set your password.
      </p>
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


def send_shift_assignment_email(
    to_email: str,
    student_name: str,
    tenant_name: str,
    show_title: str,
    shift_role: str,
    show_date: str,
    show_time: str,
    profile_url: str,
    vessel_config: dict | None = None,
) -> bool:
    """Notify a student that a stage manager has assigned them to a volunteer shift.

    Dispatched immediately after ``assign_shift()`` sets status='requested'.
    The student visits their profile page to accept or decline — hence the CTA
    links to ``profile_url``.

    Args:
        to_email:      Recipient address (student).
        student_name:  Student's display name.
        tenant_name:   Human-readable vessel name (e.g. "BigYes Theatre").
        show_title:    Title of the show the shift belongs to.
        shift_role:    Shift role label (e.g. "Door", "Bar", "House Manager").
        show_date:     Human-readable date string (YYYY-MM-DD or formatted).
        show_time:     Show time string (e.g. "7:30 PM").
        profile_url:   Fully-qualified URL to the student's profile page where
                       they can accept or decline the shift.
        vessel_config: Decrypted vessel config for Runes key resolution.

    Returns:
        True on success or dev-mode no-op, False on transport error.
    """
    subject = f"You've been assigned a volunteer shift — {tenant_name}"
    html = f"""
    <div style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
                max-width: 540px; margin: 0 auto; background: #F4EEE2;
                border: 1.5px solid #141210; border-radius: 4px; overflow: hidden;">

      <!-- Header bar -->
      <div style="background: #141210; padding: 20px 28px;">
        <p style="margin: 0; color: #FFC629; font-size: 11px;
                  letter-spacing: 0.14em; text-transform: uppercase;
                  font-weight: 700;">
          {tenant_name}
        </p>
        <h1 style="margin: 6px 0 0; color: #F4EEE2; font-size: 22px;
                   font-weight: 900; letter-spacing: -0.02em; line-height: 1.2;">
          Volunteer Shift<br/>
          <span style="color: #FFC629;">Response Needed</span>
        </h1>
      </div>

      <!-- Body -->
      <div style="padding: 28px;">
        <p style="margin: 0 0 16px; color: #141210; font-size: 15px; line-height: 1.6;">
          Hi <strong>{student_name}</strong>,
        </p>
        <p style="margin: 0 0 20px; color: #2A2723; font-size: 14px; line-height: 1.6;">
          A stage manager has assigned you to the following volunteer shift.
          Please log in to confirm whether you can take it on.
        </p>

        <!-- Shift details card -->
        <table style="width: 100%; border: 1.5px solid #141210; border-radius: 4px;
                      background: #ECE3D0; border-collapse: collapse; margin-bottom: 24px;">
          <tr>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 11px; color: #5C544A; text-transform: uppercase;
                       letter-spacing: 0.12em; font-weight: 700; width: 38%;">
              Show
            </td>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 14px; color: #141210; font-weight: 600;">
              {show_title}
            </td>
          </tr>
          <tr>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 11px; color: #5C544A; text-transform: uppercase;
                       letter-spacing: 0.12em; font-weight: 700;">
              Role
            </td>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 14px; color: #141210; font-weight: 600;">
              {shift_role}
            </td>
          </tr>
          <tr>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 11px; color: #5C544A; text-transform: uppercase;
                       letter-spacing: 0.12em; font-weight: 700;">
              Date
            </td>
            <td style="padding: 10px 14px; border-bottom: 1px solid #E2D6BB;
                       font-size: 14px; color: #141210;">
              {show_date}
            </td>
          </tr>
          <tr>
            <td style="padding: 10px 14px;
                       font-size: 11px; color: #5C544A; text-transform: uppercase;
                       letter-spacing: 0.12em; font-weight: 700;">
              Time
            </td>
            <td style="padding: 10px 14px;
                       font-size: 14px; color: #141210;">
              {show_time}
            </td>
          </tr>
        </table>

        <!-- CTA -->
        <div style="text-align: center; margin: 28px 0 8px;">
          <a href="{profile_url}"
             style="display: inline-block; background: #FFC629;
                    color: #141210; text-decoration: none;
                    padding: 13px 32px; border: 1.5px solid #141210;
                    border-radius: 4px; font-weight: 700; font-size: 14px;
                    box-shadow: 4px 4px 0 0 #141210; letter-spacing: 0.01em;">
            View &amp; Respond to Shift
          </a>
        </div>
      </div>

      <!-- Footer -->
      <div style="border-top: 1px solid #E2D6BB; padding: 16px 28px;
                  background: #ECE3D0;">
        <p style="margin: 0; color: #5C544A; font-size: 11px; line-height: 1.5;">
          This shift is <strong>pending your response</strong>. If you cannot
          make it, please decline so the slot can be offered to someone else.<br/>
          Sent by {tenant_name}.
        </p>
      </div>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_password_reset_email(
    to_email: str,
    full_name: str,
    tenant_name: str,
    reset_url: str,
    expiry_minutes: int = 30,
    vessel_config: dict | None = None,
) -> bool:
    """Dispatch a password-reset link to the requesting member.

    The reset_url must already contain the signed expiration token — this
    function treats it as an opaque string and embeds it directly.
    The link is valid for expiry_minutes (shown in the email for UX clarity
    but enforced server-side via the token expiry timestamp).

    Args:
        to_email:        Recipient address.
        full_name:       Member's display name.
        tenant_name:     Human-readable vessel name.
        reset_url:       Fully-qualified URL carrying the one-time reset token.
        expiry_minutes:  Token lifetime shown in the email body (server enforces it).
        vessel_config:   Decrypted vessel config for Runes key resolution.

    Returns:
        True on success or dev-mode no-op, False on transport error.
    """
    subject = f"Reset your {tenant_name} password"
    html = f"""
    <div style="font-family: sans-serif; max-width: 520px; margin: 0 auto; padding: 32px;">
      <h2 style="color: #1e1e2e;">Password Reset Request</h2>
      <p>Hello {full_name},</p>
      <p>We received a request to reset the password for your
         <strong>{tenant_name}</strong> account.
         Click the button below to choose a new password.</p>
      <div style="text-align: center; margin: 28px 0;">
        <a href="{reset_url}"
           style="background: #4f46e5; color: #fff; text-decoration: none;
                  padding: 12px 28px; border-radius: 8px; font-weight: 600;
                  font-size: 14px; display: inline-block;">
          Reset My Password
        </a>
      </div>
      <p style="color: #6b7280; font-size: 13px;">
        This link expires in <strong>{expiry_minutes} minutes</strong>.
        If you did not request a password reset, you can safely ignore this email.
      </p>
      <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 24px 0;"/>
      <p style="color: #6b7280; font-size: 12px;">
        For security, never share this link with anyone.<br/>
        This message was sent by {tenant_name}.
      </p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)


def send_promotion_win_email(
    to_email: str,
    student_name: str,
    tenant_name: str,
    subject: str,
    headline: str,
    paragraphs: list[str],
    vessel_config: dict | None = None,
) -> bool:
    """Tell a student which promotion the random prize draw gave them.

    The copy (subject, headline, paragraphs) is written by the promotions module so the vessel's
    voice stays out of the shared engine; this function only wraps it in the standard email frame
    and escapes everything, since promotion titles are free text typed by staff.

    Args:
        to_email:      Recipient address (student).
        student_name:  Student's display name.
        tenant_name:   Human-readable vessel name.
        subject:       Email subject line.
        headline:      Big headline inside the email.
        paragraphs:    Body paragraphs, plain text.
        vessel_config: Decrypted vessel config for Runes key resolution.

    Returns:
        True on success or dev-mode no-op, False on transport error.
    """
    from html import escape
    body = "".join(
        f'<p style="margin: 0 0 14px; color: #141210; font-size: 15px; line-height: 1.55;">{escape(p)}</p>'
        for p in paragraphs
    )
    html = f"""
    <div style="font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
                max-width: 540px; margin: 0 auto; background: #F4EEE2;
                border: 1.5px solid #141210; border-radius: 4px; overflow: hidden;">
      <div style="background: #141210; padding: 20px 28px;">
        <p style="margin: 0; color: #FFC629; font-size: 11px; letter-spacing: 0.14em;
                  text-transform: uppercase; font-weight: 700;">{escape(tenant_name)}</p>
        <h1 style="margin: 6px 0 0; color: #F4EEE2; font-size: 22px; font-weight: 900;
                   letter-spacing: -0.02em; line-height: 1.2;">{escape(headline)}</h1>
      </div>
      <div style="padding: 24px 28px;">
        <p style="margin: 0 0 14px; color: #141210; font-size: 15px;">Hi {escape(student_name)},</p>
        {body}
      </div>
      <p style="margin: 0; padding: 0 28px 20px; color: #6b655b; font-size: 12px;">
        This message was sent by {escape(tenant_name)}.
      </p>
    </div>
    """
    return _send(to_email, subject, html, vessel_config)
