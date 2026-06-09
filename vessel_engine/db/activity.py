# ── Activity Domain ───────────────────────────────────────────────────────────
"""Audit log, callboard transmission log, inbox activity, and email logs/templates.

Covers: action audit trail (log_action / get_activity_log), callboard blast
records, vessel-wide inbox activity overview, external email send audit trail,
and reusable email template CRUD.
"""
import logging
import uuid

from database import fetch_one, fetch_all
from vessel_engine.db._helpers import _db, _p, _table_exists
from vessel_engine.db.comms import _ensure_inbox_schema

_activity_log = logging.getLogger('kotodama.activity_log')


# ── Audit Log ─────────────────────────────────────────────────────────────────

def log_action(
    tenant: dict,
    actor_email: str,
    actor_name: str | None,
    actor_role: str | None,
    action: str,
    detail: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Write one entry to the vessel audit log.

    Non-blocking: any exception is logged at ERROR level but never propagated,
    so a logging failure never disrupts the actual user action. MUST NOT store
    private message bodies — log metadata only (sender, recipient, type).

    Args:
        tenant:      Active tenant dict (provides DB connection + prefix).
        actor_email: Email of the person performing the action.
        actor_name:  Display name of the actor (stored at write time).
        actor_role:  Role string: 'stage_manager', 'teacher', 'student', etc.
        action:      Short snake_case verb — e.g. 'login', 'class_created'.
        detail:      Human-readable context string (metadata only).
        ip_address:  Remote IP for security review. Optional.
    """
    try:
        p, db = _p(tenant), _db(tenant)
        db.execute(
            f"INSERT INTO {p}_activity_log "
            f"(actor_email, actor_name, actor_role, action, detail, ip_address) "
            f"VALUES (?, ?, ?, ?, ?, ?)",
            (actor_email or '', actor_name or '', actor_role or '',
             action, detail or '', ip_address or ''),
        )
        db.commit()
    except Exception as exc:
        _activity_log.error(
            'log_action failed [%s/%s]: %s',
            _p(tenant) if tenant else '?', action, exc,
            exc_info=True,
        )


def get_activity_log(
    tenant: dict,
    name_query: str | None = None,
    role_filter: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 500,
) -> list[dict]:
    """Fetch audit log entries with optional filters.

    Args:
        tenant:      Active tenant dict.
        name_query:  Case-insensitive substring against actor_name or actor_email.
        role_filter: Exact match against actor_role.
        date_from:   ISO date 'YYYY-MM-DD' — include entries on or after this date.
        date_to:     ISO date 'YYYY-MM-DD' — include entries on or before this date.
        limit:       Maximum rows returned (default 500).
    Returns:
        List of dicts with keys: id, actor_email, actor_name, actor_role, action,
        detail, ip_address, created_at. Ordered newest-first.
    """
    p, db = _p(tenant), _db(tenant)
    clauses, params = [], []

    if name_query:
        clauses.append("(LOWER(actor_name) LIKE ? OR LOWER(actor_email) LIKE ?)")
        q = f'%{name_query.lower()}%'
        params += [q, q]
    if role_filter:
        clauses.append("actor_role = ?")
        params.append(role_filter)
    if date_from:
        clauses.append("created_at >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("created_at < date(?, '+1 day')")  # include full end day
        params.append(date_to)

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)

    rows = fetch_all(
        f"SELECT id, actor_email, actor_name, actor_role, action, detail, ip_address, created_at "
        f"FROM {p}_activity_log {where} ORDER BY created_at DESC LIMIT ?",
        tuple(params), db=db,
    )
    return [dict(r) for r in rows]


# ── Callboard Transmission Log ────────────────────────────────────────────────

def _ensure_callboard_log_schema(tenant: dict) -> None:
    """Create the callboard_log table if it doesn't exist.

    Each row represents one callboard blast dispatched by any user.
    The body is stored so the SM can inspect message content via the detail drawer.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_callboard_log (
            id              TEXT PRIMARY KEY,
            sender_email    TEXT NOT NULL DEFAULT '',
            sender_name     TEXT NOT NULL DEFAULT '',
            sender_identity TEXT NOT NULL DEFAULT 'stage_manager',
            target_group    TEXT NOT NULL DEFAULT '',
            recipient_count INTEGER NOT NULL DEFAULT 0,
            subject         TEXT NOT NULL DEFAULT '',
            body            TEXT NOT NULL DEFAULT '',
            status          TEXT NOT NULL DEFAULT 'sent',
            created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def save_callboard_log(
    tenant: dict,
    sender_email: str,
    sender_name: str,
    sender_identity: str,
    target_group: str,
    recipient_count: int,
    subject: str,
    body: str,
    status: str = 'sent',
) -> str:
    """Insert a callboard blast record.

    Args:
        tenant:          Vessel tenant dict.
        sender_email:    Email of the user who dispatched the blast.
        sender_name:     Display name of the sender.
        sender_identity: Identity role string (e.g. 'stage_manager').
        target_group:    Raw target value from the UI (e.g. 'all_members',
                         a class UUID, or 'u<client_id>').
        recipient_count: Number of unique inboxes the message was delivered to.
        subject:         Message subject line.
        body:            Full message body stored for SM inspection.
        status:          'sent' or 'failed'.
    Returns:
        UUID of the new callboard_log row.
    """
    _ensure_callboard_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    log_id = str(uuid.uuid4())
    db.execute(
        f"INSERT INTO {p}_callboard_log "
        f"(id, sender_email, sender_name, sender_identity, target_group, "
        f"recipient_count, subject, body, status) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (log_id, sender_email, sender_name, sender_identity, target_group,
         recipient_count, subject, body, status),
    )
    db.commit()
    return log_id


def get_callboard_logs(tenant: dict, limit: int = 200) -> list[dict]:
    """Return callboard blast log entries, newest first.

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of callboard_log row dicts.
    """
    _ensure_callboard_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT * FROM {p}_callboard_log ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


def get_callboard_log_detail(tenant: dict, log_id: str) -> dict | None:
    """Return a single callboard log entry with per-recipient inbox thread data.

    Joins against {p}_inbox to collect read/reply state for each recipient
    matched on sender_email + subject within a ±30-second window of the log
    timestamp.

    Args:
        tenant: Vessel tenant dict.
        log_id: UUID of the callboard_log row.
    Returns:
        Log dict with an extra 'threads' list, or None if not found.
    """
    _ensure_callboard_log_schema(tenant)
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    row = fetch_one(
        f"SELECT * FROM {p}_callboard_log WHERE id = ?", (log_id,), db=db
    )
    if not row:
        return None

    log = dict(row)

    inbox_rows = fetch_all(
        f"SELECT i.id, i.recipient_email, i.is_read, i.created_at, "
        f"  c.full_name AS recipient_name "
        f"FROM {p}_inbox i "
        f"LEFT JOIN {p}_clients c ON c.email = i.recipient_email "
        f"WHERE i.sender_email = ? AND i.subject = ? "
        f"  AND ABS(JULIANDAY(i.created_at) - JULIANDAY(?)) < (30.0/86400) "
        f"ORDER BY i.created_at",
        (log['sender_email'], log['subject'], log['created_at']),
        db=db,
    )

    threads = []
    for ir in inbox_rows:
        replies = []
        if _table_exists(db, f'{p}_inbox_replies'):
            reply_rows = fetch_all(
                f"SELECT * FROM {p}_inbox_replies WHERE message_id = ? ORDER BY created_at",
                (ir['id'],), db=db,
            )
            replies = [dict(r) for r in reply_rows]
        threads.append({
            'member_id':       ir['id'],
            'recipient_email': ir['recipient_email'],
            'recipient_name':  ir['recipient_name'] or ir['recipient_email'],
            'is_read':         bool(ir['is_read']),
            'replies':         replies,
        })

    log['threads'] = threads
    return log


# ── Vessel-Wide Inbox Activity ────────────────────────────────────────────────

def get_inbox_activity(tenant: dict, limit: int = 300) -> list[dict]:
    """Return all inbox messages across the vessel, newest first.

    Used by the Callboard Transmission Log 'All Inbox Activity' tab so the
    stage manager can see every message sent by any user. Body is intentionally
    excluded — only metadata is returned (sender, recipient, subject, read state).

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of metadata dicts: id, sender_email, sender_name, sender_identity,
        recipient_email, recipient_name, subject, is_read, created_at.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT i.id, i.sender_email, i.sender_name, i.recipient_email, "
        f"  i.subject, i.is_read, i.created_at, "
        f"  cs.identity AS sender_identity, "
        f"  cr.full_name AS recipient_name "
        f"FROM {p}_inbox i "
        f"LEFT JOIN {p}_clients cs ON cs.email = i.sender_email "
        f"LEFT JOIN {p}_clients cr ON cr.email = i.recipient_email "
        f"ORDER BY i.created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


# ── Email Send Log ────────────────────────────────────────────────────────────

def _ensure_email_log_schema(tenant: dict) -> None:
    """Create the email_log table if it doesn't exist.

    Stores one row per transactional email dispatched via Resend or SMTP
    for the stage manager's external communications audit trail.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_email_log (
            id                TEXT PRIMARY KEY,
            recipient_email   TEXT NOT NULL DEFAULT '',
            recipient_name    TEXT NOT NULL DEFAULT '',
            subject           TEXT NOT NULL DEFAULT '',
            template_slug     TEXT DEFAULT NULL,
            resend_message_id TEXT DEFAULT NULL,
            status            TEXT NOT NULL DEFAULT 'sent',
            created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def save_email_log(
    tenant: dict,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    template_slug: str | None = None,
    resend_message_id: str | None = None,
    status: str = 'sent',
) -> str:
    """Insert one external email send record.

    Args:
        tenant:            Vessel tenant dict.
        recipient_email:   Destination address.
        recipient_name:    Recipient display name.
        subject:           Email subject line.
        template_slug:     Optional slug of the email template used.
        resend_message_id: Optional message ID returned by the Resend API.
        status:            'sent', 'failed', or 'bounced'.
    Returns:
        UUID of the new email_log row.
    """
    _ensure_email_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    log_id = str(uuid.uuid4())
    db.execute(
        f"INSERT INTO {p}_email_log "
        f"(id, recipient_email, recipient_name, subject, template_slug, "
        f"resend_message_id, status) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?)",
        (log_id, recipient_email, recipient_name, subject,
         template_slug, resend_message_id, status),
    )
    db.commit()
    return log_id


def get_email_logs(tenant: dict, limit: int = 200) -> list[dict]:
    """Return external email send history, newest first.

    Args:
        tenant: Vessel tenant dict.
        limit:  Maximum rows to return.
    Returns:
        List of email_log row dicts.
    """
    _ensure_email_log_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(
        f"SELECT * FROM {p}_email_log ORDER BY created_at DESC LIMIT ?",
        (limit,), db=db,
    )
    return [dict(r) for r in rows]


# ── Email Templates ───────────────────────────────────────────────────────────

def _ensure_email_templates_schema(tenant: dict) -> None:
    """Create the email_templates table if it doesn't exist.

    Each row stores one reusable template passed to the Resend API.
    html_body should use inline styles for maximum email-client compatibility.
    """
    p, db = _p(tenant), _db(tenant)
    db.execute(
        f"""CREATE TABLE IF NOT EXISTS {p}_email_templates (
            id           TEXT PRIMARY KEY,
            slug         TEXT NOT NULL UNIQUE,
            name         TEXT NOT NULL DEFAULT '',
            subject      TEXT NOT NULL DEFAULT '',
            preview_text TEXT NOT NULL DEFAULT '',
            html_body    TEXT NOT NULL DEFAULT '',
            is_active    INTEGER NOT NULL DEFAULT 1,
            created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.commit()


def get_email_templates(tenant: dict) -> list[dict]:
    """Return all email templates ordered alphabetically by name.

    Args:
        tenant: Vessel tenant dict.
    Returns:
        List of email_template row dicts.
    """
    _ensure_email_templates_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    rows = fetch_all(f"SELECT * FROM {p}_email_templates ORDER BY name", (), db=db)
    return [dict(r) for r in rows]


def upsert_email_template(
    tenant: dict,
    slug: str,
    name: str,
    subject: str,
    html_body: str,
    preview_text: str = '',
    is_active: bool = True,
    template_id: str | None = None,
) -> str:
    """Create or update an email template by slug.

    If a row with the given slug exists it is updated in-place; otherwise a
    new row is inserted. template_id takes precedence over slug for updates.

    Args:
        tenant:       Vessel tenant dict.
        slug:         Unique machine-readable identifier (e.g. 'welcome_email').
        name:         Human-readable display name.
        subject:      Email subject line (may contain {{variable}} placeholders).
        html_body:    Full HTML email body with inline styles.
        preview_text: Short preview snippet shown in email client inboxes.
        is_active:    Whether the template is available for use.
        template_id:  If provided, update that specific row regardless of slug.
    Returns:
        UUID of the created or updated template row.
    """
    _ensure_email_templates_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    existing = None
    if template_id:
        existing = fetch_one(
            f"SELECT id FROM {p}_email_templates WHERE id = ?", (template_id,), db=db
        )
    if not existing:
        existing = fetch_one(
            f"SELECT id FROM {p}_email_templates WHERE slug = ?", (slug,), db=db
        )

    if existing:
        tid = existing['id']
        db.execute(
            f"UPDATE {p}_email_templates "
            f"SET slug=?, name=?, subject=?, html_body=?, preview_text=?, "
            f"    is_active=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (slug, name, subject, html_body, preview_text, int(is_active), tid),
        )
        db.commit()
        return tid

    tid = str(uuid.uuid4())
    db.execute(
        f"INSERT INTO {p}_email_templates "
        f"(id, slug, name, subject, html_body, preview_text, is_active) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?)",
        (tid, slug, name, subject, html_body, preview_text, int(is_active)),
    )
    db.commit()
    return tid
