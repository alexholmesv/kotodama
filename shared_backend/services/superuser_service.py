"""Platform administration: vessel lookup, suspension, and owner provisioning.

KamiSama-only operations for managing tenants and creating first accounts.
"""
import uuid
from datetime import datetime
from database import open_platform_db, open_tenant_db
from shared_backend.auth.permissions import get_audit_actor
from shared_backend.services.password_setup import issue_setup_token, unusable_password_hash


def get_all_tenants() -> list[dict]:
    """Fetch all vessels, ordered by creation date (newest first).

    Returns:
        list of vessel dicts
    """
    db = open_platform_db()
    rows = db.execute("SELECT * FROM vessels ORDER BY created_at DESC").fetchall()
    db.close()
    return [dict(r) for r in rows]


def get_tenant_by_slug(slug: str) -> dict | None:
    """Look up a single vessel by slug.

    Args:
        slug: vessel slug

    Returns:
        vessel dict or None if not found
    """
    db = open_platform_db()
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone()
    db.close()
    return dict(row) if row else None


def get_kamisama_person() -> dict | None:
    """Fetch the root platform admin (KamiSama) account.

    Returns:
        persons dict for KamiSama, or None if not seeded
    """
    db = open_platform_db()
    row = db.execute(
        "SELECT * FROM persons WHERE role = 'kotodama_admin' AND full_name = 'KamiSama' LIMIT 1"
    ).fetchone()
    db.close()
    return dict(row) if row else None


def log_platform_audit(
    actor_email: str,
    action: str,
    tenant_slug: str = None,
    details: str = None,
    ip_address: str = None
):
    """Write an audit log entry to platform_audit_log table.

    Args:
        actor_email: who performed the action
        action: action type (e.g. 'suspend_tenant', 'reactivate_tenant')
        tenant_slug: optional vessel slug (if action targets a tenant)
        details: optional description (e.g. suspension reason)
        ip_address: optional client IP

    Returns:
        None
    """
    db = open_platform_db()
    db.execute(
        """INSERT INTO platform_audit_log (actor_email, action, tenant_slug, details, ip_address, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (actor_email, action, tenant_slug, details, ip_address, datetime.utcnow().isoformat())
    )
    db.commit()
    db.close()


def suspend_tenant(slug: str, reason: str, actor_person: dict):
    """Suspend a vessel (block all access until reactivated).

    Args:
        slug: vessel slug
        reason: suspension reason (stored as suspension_reason)
        actor_person: KamiSama person dict (for audit trail)

    Returns:
        None
    """
    now = datetime.utcnow().isoformat()
    db = open_platform_db()
    db.execute(
        """UPDATE vessels
           SET status = 'suspended', suspension_reason = ?, suspended_at = ?, updated_at = ?
           WHERE vessel_slug = ?""",
        (reason, now, now, slug)
    )
    db.commit()
    db.close()
    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="suspend_tenant",
        tenant_slug=slug,
        details=reason,
    )


def reactivate_tenant(slug: str, actor_person: dict):
    """Reactivate a suspended vessel.

    Args:
        slug: vessel slug
        actor_person: KamiSama person dict (for audit trail)

    Returns:
        None
    """
    now = datetime.utcnow().isoformat()
    db = open_platform_db()
    db.execute(
        """UPDATE vessels
           SET status = 'active', suspension_reason = NULL, suspended_at = NULL, updated_at = ?
           WHERE vessel_slug = ?""",
        (now, slug)
    )
    db.commit()
    db.close()
    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="reactivate_tenant",
        tenant_slug=slug,
    )


def _link_existing_person_as_owner(db, person, tenant_slug: str) -> None:
    """Give an existing platform account an owner identity in one more vessel.

    Raises ValueError for the KamiSama account (vessel logins exclude it) and for
    anyone who already has an identity in this vessel (login picks one identity
    per vessel, so a second one would be ambiguous).
    """
    if person['role'] == 'kotodama_admin':
        raise ValueError(
            f"'{person['email']}' is the KamiSama account and cannot own a vessel. "
            "Use a different email."
        )
    has_access = db.execute(
        "SELECT identity_type FROM identities WHERE person_id = ? AND tenant_slug = ?",
        (person['id'], tenant_slug),
    ).fetchone()
    if has_access:
        raise ValueError(
            f"'{person['email']}' already has access to this vessel "
            f"as {has_access['identity_type']}."
        )
    db.execute(
        """INSERT INTO identities (id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at)
           VALUES (?, ?, ?, 'owner', 1, 1, ?)""",
        (str(uuid.uuid4()), person['id'], tenant_slug, datetime.utcnow().isoformat()),
    )


def summon_vessel_owner(
    tenant_slug: str,
    email: str,
    full_name: str,
    actor_person: dict,
) -> str | None:
    """
    Provision an owner account for a vessel.

    New email: creates a locked account (random unknown password) and returns the
    raw one-time set-password token. The caller emails it; nobody sees a password.

    Email already on the platform: links that account as owner of this vessel and
    returns None (the person signs in with their existing password). Refuses the
    KamiSama account and anyone who already has access to this vessel.
    """
    db = open_platform_db()
    existing = db.execute(
        "SELECT id, email, role FROM persons WHERE LOWER(email) = LOWER(?)", (email,)
    ).fetchone()
    if existing:
        try:
            _link_existing_person_as_owner(db, existing, tenant_slug)
            db.commit()
        finally:
            db.close()
        log_platform_audit(
            actor_email=get_audit_actor(actor_person),
            action="link_vessel_owner",
            tenant_slug=tenant_slug,
            details=f"Existing account linked as owner: {existing['email']}",
        )
        return None

    person_id = str(uuid.uuid4())
    identity_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    db.execute(
        "INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (person_id, email, unusable_password_hash(), full_name, 'tenant_admin', 1, now)
    )
    db.execute(
        """INSERT INTO identities (id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at)
           VALUES (?, ?, ?, 'owner', 1, 1, ?)""",
        (identity_id, person_id, tenant_slug, now)
    )
    raw_token = issue_setup_token(db, person_id)
    db.commit()
    db.close()

    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="summon_vessel_owner",
        tenant_slug=tenant_slug,
        details=f"Owner provisioned: {email} ({full_name})",
    )
    return raw_token


def send_owner_password_link(tenant_slug: str, person_id: str, actor_person: dict) -> dict:
    """Issue a fresh one-time set-password token for an existing owner of this vessel.

    Returns {'token', 'email', 'full_name'} so the caller can email the link.
    The old password keeps working until the owner uses the link.

    Raises ValueError if the person is not an owner of this vessel, or is KamiSama.
    """
    db = open_platform_db()
    try:
        row = db.execute(
            """SELECT p.id, p.email, p.full_name, p.role FROM identities i
               JOIN persons p ON p.id = i.person_id
               WHERE i.person_id = ? AND i.tenant_slug = ? AND i.is_owner = 1""",
            (person_id, tenant_slug),
        ).fetchone()
        if not row:
            raise ValueError("No owner identity found for this person in this vessel.")
        if row['role'] == 'kotodama_admin':
            raise ValueError("The KamiSama account cannot be reset from here.")
        raw_token = issue_setup_token(db, row['id'])
        db.commit()
    finally:
        db.close()
    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="send_owner_password_link",
        tenant_slug=tenant_slug,
        details=f"Set-password link issued for {row['email']}",
    )
    return {'token': raw_token, 'email': row['email'], 'full_name': row['full_name']}


def dismiss_vessel_owner(tenant_slug: str, person_id: str, actor_person: dict) -> None:
    db = open_platform_db()
    row = db.execute(
        """SELECT p.email FROM identities i
           JOIN persons p ON p.id = i.person_id
           WHERE i.person_id = ? AND i.tenant_slug = ? AND i.is_owner = 1""",
        (person_id, tenant_slug),
    ).fetchone()
    if not row:
        db.close()
        raise ValueError("No owner identity found for this person in this vessel.")

    owner_email = row["email"]

    tenant_db = open_tenant_db(tenant_slug)
    table = tenant_db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='by_clients'"
    ).fetchone()
    if table:
        tenant_db.execute("DELETE FROM by_clients WHERE email = ?", (owner_email,))
        tenant_db.commit()
    tenant_db.close()

    db.execute(
        "DELETE FROM identities WHERE person_id = ? AND tenant_slug = ?",
        (person_id, tenant_slug),
    )
    remaining = db.execute(
        "SELECT COUNT(*) FROM identities WHERE person_id = ?", (person_id,)
    ).fetchone()[0]
    if remaining == 0:
        db.execute("DELETE FROM persons WHERE id = ?", (person_id,))
    db.commit()
    db.close()

    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="dismiss_vessel_owner",
        tenant_slug=tenant_slug,
        details=f"owner dismissed: {owner_email} (person_id={person_id})",
    )


def get_vessel_owners(tenant_slug: str) -> list[dict]:
    db = open_platform_db()
    rows = db.execute(
        """SELECT p.id, p.email, p.full_name, p.is_active, i.created_at
           FROM identities i JOIN persons p ON p.id = i.person_id
           WHERE i.tenant_slug = ? AND i.is_owner = 1""",
        (tenant_slug,)
    ).fetchall()
    db.close()
    return [dict(r) for r in rows]


def get_audit_log(limit: int = 100, tenant_slug: str = None) -> list[dict]:
    db = open_platform_db()
    if tenant_slug:
        rows = db.execute(
            "SELECT * FROM platform_audit_log WHERE tenant_slug = ? ORDER BY created_at DESC LIMIT ?",
            (tenant_slug, limit)
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM platform_audit_log ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
    db.close()
    return [dict(r) for r in rows]
