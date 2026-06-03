import json
import uuid
import os
from datetime import datetime
from database import open_platform_db
from shared_backend.auth.crypto import encrypt_config, decrypt_config

DEFAULT_CONFIG = {
    "use_multirole_views": False,
    # i18n runes — base_language sets the primary locale; allow_multilang
    # exposes the navbar language selector when cast True.
    "base_language": "en",
    "allow_multilang": False,
    "features": {
        "wealth_tapestry": True,
        "client_crud": True,
        "email_notifications": True,
        "google_drive_backup": False,
    }
}


def create_tenant(
    slug: str,
    name: str,
    subdomain: str,
    business_type: str,
    schema_prefix: str,
    instance_path: str,
    custom_domain: str = None,
    config_overrides: dict = None,
) -> str:
    config = {**DEFAULT_CONFIG}
    if config_overrides:
        config.update(config_overrides)
    encrypted_config = encrypt_config(json.dumps(config))

    tenant_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    db = open_platform_db()
    db.execute(
        """INSERT INTO vessels
               (id, vessel_slug, name, subdomain, status, elemental_affinity, arcana_tier, instance_path,
                custom_domain, runes, created_at, updated_at)
           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?)""",
        (tenant_id, slug, name, subdomain, business_type, schema_prefix,
         instance_path, custom_domain, encrypted_config, now, now)
    )
    db.commit()
    db.close()
    return tenant_id


def get_tenant_config(tenant: dict) -> dict:
    """Decrypt and parse tenant runes; falls back to defaults if absent."""
    raw = tenant.get('runes') or tenant.get('config')
    if not raw:
        return {**DEFAULT_CONFIG}
    return json.loads(decrypt_config(raw))


def update_tenant_config(tenant_slug: str, config_updates: dict):
    """Deep-merge config_updates into the existing vessel runes and re-encrypt."""
    db = open_platform_db()
    row = db.execute("SELECT runes FROM vessels WHERE vessel_slug = ?", (tenant_slug,)).fetchone()
    if not row:
        db.close()
        raise ValueError(f"Vessel '{tenant_slug}' not found.")

    existing = json.loads(decrypt_config(row[0])) if row[0] else {**DEFAULT_CONFIG}
    existing.update(config_updates)
    encrypted = encrypt_config(json.dumps(existing))

    db.execute(
        "UPDATE vessels SET runes = ?, updated_at = ? WHERE vessel_slug = ?",
        (encrypted, datetime.utcnow().isoformat(), tenant_slug)
    )
    db.commit()
    db.close()


def toggle_multirole_views(tenant_slug: str, enabled: bool):
    """Flip the use_multirole_views plan flag for on-the-fly plan upgrades."""
    update_tenant_config(tenant_slug, {"use_multirole_views": enabled})


def toggle_feature(tenant_slug: str, feature_key: str, enabled: bool):
    """Activate or dispel a named feature rune for a vessel."""
    db = open_platform_db()
    row = db.execute("SELECT runes FROM vessels WHERE vessel_slug = ?", (tenant_slug,)).fetchone()
    if not row:
        db.close()
        raise ValueError(f"Vessel '{tenant_slug}' not found.")

    config = json.loads(decrypt_config(row[0])) if row[0] else {**DEFAULT_CONFIG}
    if 'features' not in config:
        config['features'] = {}
    config['features'][feature_key] = enabled
    encrypted = encrypt_config(json.dumps(config))

    db.execute(
        "UPDATE vessels SET runes = ?, updated_at = ? WHERE vessel_slug = ?",
        (encrypted, datetime.utcnow().isoformat(), tenant_slug)
    )
    db.commit()
    db.close()
