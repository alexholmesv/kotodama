import uuid
import secrets
from datetime import datetime
from database import open_platform_db
from shared_backend.auth.permissions import get_audit_actor


def get_all_tenants() -> list[dict]:
    db = open_platform_db()
    rows = db.execute("SELECT * FROM vessels ORDER BY created_at DESC").fetchall()
    db.close()
    return [dict(r) for r in rows]


def get_tenant_by_slug(slug: str) -> dict | None:
    db = open_platform_db()
    row = db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone()
    db.close()
    return dict(row) if row else None


def get_kamisama_person() -> dict | None:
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
    db = open_platform_db()
    db.execute(
        """INSERT INTO platform_audit_log (actor_email, action, tenant_slug, details, ip_address, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (actor_email, action, tenant_slug, details, ip_address, datetime.utcnow().isoformat())
    )
    db.commit()
    db.close()


def suspend_tenant(slug: str, reason: str, actor_person: dict):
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


def summon_vessel_owner(
    tenant_slug: str,
    email: str,
    full_name: str,
    actor_person: dict,
) -> str:
    """
    Provision an owner account for a vessel. Returns the one-time temp password.
    KamiSama must display it immediately — it is not stored in plaintext.
    """
    import bcrypt

    db = open_platform_db()
    existing = db.execute("SELECT id FROM persons WHERE email = ?", (email,)).fetchone()
    if existing:
        db.close()
        raise ValueError(f"An account with email '{email}' already exists.")

    temp_password = secrets.token_urlsafe(12)
    password_hash = bcrypt.hashpw(temp_password.encode(), bcrypt.gensalt(rounds=12)).decode()
    person_id = str(uuid.uuid4())
    identity_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    db.execute(
        "INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (person_id, email, password_hash, full_name, 'tenant_admin', 1, now)
    )
    db.execute(
        """INSERT INTO identities (id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at)
           VALUES (?, ?, ?, 'owner', 1, 1, ?)""",
        (identity_id, person_id, tenant_slug, now)
    )
    db.commit()
    db.close()

    log_platform_audit(
        actor_email=get_audit_actor(actor_person),
        action="summon_vessel_owner",
        tenant_slug=tenant_slug,
        details=f"Owner provisioned: {email} ({full_name})",
    )
    return temp_password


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
