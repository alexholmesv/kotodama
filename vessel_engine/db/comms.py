# ── Communications Domain ────────────────────────────────────────────────────
"""Vessel inbox messaging — send, read, reply, and unread counts.

Covers: inbox schema bootstrap, message send/receive, threaded replies,
read-state management, and unread badge counts.
"""
import uuid

from database import fetch_one, fetch_all, execute
from vessel_engine.db._helpers import _db, _p


# ── Schema Bootstrap ─────────────────────────────────────────────────────────

def _ensure_inbox_schema(tenant: dict) -> None:
    """Create the inbox and inbox_replies tables if they don't exist yet."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox (
            id              TEXT PRIMARY KEY,
            sender_email    TEXT NOT NULL,
            sender_name     TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            subject         TEXT NOT NULL,
            body            TEXT NOT NULL DEFAULT '',
            is_read         INTEGER NOT NULL DEFAULT 0,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute(f"""
        CREATE TABLE IF NOT EXISTS {p}_inbox_replies (
            id           TEXT PRIMARY KEY,
            message_id   TEXT NOT NULL REFERENCES {p}_inbox(id),
            sender_email TEXT NOT NULL,
            sender_name  TEXT NOT NULL,
            body         TEXT NOT NULL,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


# ── Send / Receive ────────────────────────────────────────────────────────────

def send_inbox_message(tenant: dict, sender_email: str, sender_name: str,
                       recipient_email: str, subject: str, body: str) -> str:
    """Insert a message into the recipient's inbox.

    Args:
        tenant:          Vessel tenant dict.
        sender_email:    Sender's email address.
        sender_name:     Sender's display name.
        recipient_email: Recipient's email address.
        subject:         Message subject line.
        body:            Message body text.
    Returns:
        UUID of the created inbox row.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    msg_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox (id, sender_email, sender_name, recipient_email, subject, body) "
        f"VALUES (?, ?, ?, ?, ?, ?)",
        (msg_id, sender_email, sender_name, recipient_email, subject, body), db=db
    )
    return msg_id


def get_inbox_messages(tenant: dict, recipient_email: str) -> list[dict]:
    """Return all inbox messages for a user (received + sent), newest first, with replies.

    Received rows have recipient_email = current_user; sent rows have
    sender_email = current_user AND recipient_email != current_user. Both are
    merged and sorted by created_at DESC for a unified view. Each row has a
    ``_is_sent`` bool flag and a ``replies`` list for the thread.

    Args:
        tenant:          Vessel tenant dict.
        recipient_email: Email of the inbox owner.
    Returns:
        List of message dicts, each with ``replies`` list and ``_is_sent`` bool.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)

    received = fetch_all(
        f"SELECT * FROM {p}_inbox WHERE recipient_email = ? ORDER BY created_at DESC",
        (recipient_email,), db=db
    )
    sent = fetch_all(
        f"SELECT * FROM {p}_inbox "
        f"WHERE sender_email = ? AND recipient_email != ? ORDER BY created_at DESC",
        (recipient_email, recipient_email), db=db
    )

    # Merge and de-duplicate — a message could theoretically match both clauses
    seen: set = set()
    merged = []
    for m in received:
        if m['id'] not in seen:
            seen.add(m['id'])
            merged.append({**dict(m), '_is_sent': False})
    for m in sent:
        if m['id'] not in seen:
            seen.add(m['id'])
            merged.append({**dict(m), '_is_sent': True})
    merged.sort(key=lambda x: x.get('created_at') or '', reverse=True)

    result = []
    for d in merged:
        replies = fetch_all(
            f"SELECT * FROM {p}_inbox_replies WHERE message_id = ? ORDER BY created_at",
            (d['id'],), db=db
        )
        d['replies'] = [dict(r) for r in replies]
        result.append(d)
    return result


def get_inbox_unread_count(tenant: dict, recipient_email: str) -> int:
    """Return the number of unread messages for a recipient.

    Args:
        tenant:          Vessel tenant dict.
        recipient_email: Email address of the recipient.
    Returns:
        Count of unread inbox rows.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_inbox WHERE recipient_email = ? AND is_read = 0",
        (recipient_email,), db=db
    )
    return row['cnt'] if row else 0


def mark_inbox_message_read(tenant: dict, message_id: str) -> None:
    """Mark a single inbox message as read.

    Args:
        tenant:     Vessel tenant dict.
        message_id: UUID of the message row to mark.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_inbox SET is_read = 1 WHERE id = ?",
        (message_id,), db=db
    )


def mark_all_inbox_messages_read(tenant: dict, recipient_email: str) -> None:
    """Mark every unread message addressed to recipient_email as read.

    execute() always commits and returns None (see database.py) -- it
    doesn't surface a rowcount -- so this reports success/failure only;
    the caller re-fetches the unread count afterward if it needs a number.

    Args:
        tenant:          Vessel tenant dict.
        recipient_email: Email address of the inbox owner.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    execute(
        f"UPDATE {p}_inbox SET is_read = 1 WHERE recipient_email = ? AND is_read = 0",
        (recipient_email,), db=db
    )


def delete_inbox_messages(tenant: dict, message_ids: list[str]) -> int:
    """Permanently delete inbox messages (and their replies) by id.

    Hard delete, no undo -- used by the Callboard's Inbox Activity bulk-delete
    tool so a stage manager can clear out test/stale messages.

    Args:
        tenant:      Vessel tenant dict.
        message_ids: List of inbox row UUIDs to remove.
    Returns:
        Number of inbox rows actually deleted (ids that didn't exist are
        silently skipped).
    """
    _ensure_inbox_schema(tenant)
    ids = [m for m in (message_ids or []) if m]
    if not ids:
        return 0
    p, db = _p(tenant), _db(tenant)
    placeholders = ','.join('?' for _ in ids)
    row = fetch_one(
        f"SELECT COUNT(*) AS cnt FROM {p}_inbox WHERE id IN ({placeholders})",
        ids, db=db,
    )
    deleted = row['cnt'] if row else 0
    execute(f"DELETE FROM {p}_inbox_replies WHERE message_id IN ({placeholders})", ids, db=db)
    execute(f"DELETE FROM {p}_inbox WHERE id IN ({placeholders})", ids, db=db)
    return deleted


def add_inbox_reply(tenant: dict, message_id: str,
                    sender_email: str, sender_name: str, body: str) -> str:
    """Append a reply to an inbox thread.

    Args:
        tenant:       Vessel tenant dict.
        message_id:   UUID of the parent inbox message.
        sender_email: Replier's email address.
        sender_name:  Replier's display name.
        body:         Reply body text.
    Returns:
        UUID of the created reply row.
    """
    _ensure_inbox_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    reply_id = str(uuid.uuid4())
    execute(
        f"INSERT INTO {p}_inbox_replies (id, message_id, sender_email, sender_name, body) "
        f"VALUES (?, ?, ?, ?, ?)",
        (reply_id, message_id, sender_email, sender_name, body), db=db
    )
    return reply_id
