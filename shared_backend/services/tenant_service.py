"""Tenant (vessel) registration and configuration management.

Handles vessel creation, config (Runes) storage/retrieval (encrypted),
feature flag toggling, and API key lookup with platform-wide fallback.
"""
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
    "allow_multilang": None,   # None = auto (on when the vessel has 2+ languages); True/False = forced
    # Per-vessel superadmin emails, in ADDITION to the legacy hardcoded
    # _SUPERADMIN_EMAILS set in vessel_engine/context.py (that set stays as
    # a backward-compat fallback for BigYes's existing 3 accounts -- never
    # remove entries from it without a real migration). New vessels should
    # configure their own superadmin accounts here via
    # update_tenant_config(slug, {"superadmin_emails": [...]}) instead of
    # editing engine code. See vessel_engine.context.is_superadmin_email().
    "superadmin_emails": [],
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
    """Register a new vessel (tenant) in the platform.

    Args:
        slug: unique vessel identifier (e.g. 'bigyes')
        name: display name (e.g. 'Big Yes Theatre')
        subdomain: DNS subdomain (e.g. 'bigyes')
        business_type: elemental affinity (school/dojo/gym/retailer/producer)
        schema_prefix: database table prefix (e.g. 'yes')
        instance_path: filesystem path to vessel submodule
        custom_domain: optional custom domain for this vessel
        config_overrides: optional dict to merge into default Runes

    Returns:
        Vessel UUID (id)
    """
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
    """Decrypt and parse tenant Runes (configuration).

    Args:
        tenant: vessel dict (must have 'runes' or 'config' key with encrypted blob)

    Returns:
        dict: decrypted config (defaults to DEFAULT_CONFIG if absent)
    """
    raw = tenant.get('runes') or tenant.get('config')
    if not raw:
        return {**DEFAULT_CONFIG}
    return json.loads(decrypt_config(raw))


def update_tenant_config(tenant_slug: str, config_updates: dict):
    """Merge updates into vessel Runes and persist (re-encrypted).

    Args:
        tenant_slug: vessel slug
        config_updates: dict to merge into existing config (shallow merge)

    Raises:
        ValueError: if vessel_slug not found
    """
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
    """Enable/disable multirole view support (Arcana plan upgrade).

    Args:
        tenant_slug: vessel slug
        enabled: True to enable Major Arcana (multirole views), False for Minor

    Returns:
        None
    """
    update_tenant_config(tenant_slug, {"use_multirole_views": enabled})


def get_vessel_api_key(config: dict, key_name: str, env_fallback: str | None = None) -> str | None:
    """Return an API key from vessel Runes, falling back to os.environ.

    Lookup order:
      1. config['api_keys'][key_name]  — per-vessel secret stored in Runes
      2. os.environ[env_fallback]      — platform-wide .env override (if supplied)
      3. os.environ[key_name.upper()]  — conventional uppercase env var

    Args:
        config:       Decrypted vessel config dict (from get_tenant_config).
        key_name:     Snake-case key identifier (e.g. 'resend_api_key').
        env_fallback: Optional explicit env-var name to check before the default.

    Returns:
        The key string, or None if absent everywhere.
    """
    # 1 — Per-vessel Runes take highest precedence
    runes_val = config.get('api_keys', {}).get(key_name, '').strip()
    if runes_val:
        return runes_val

    # 2/3 — Platform env fallback
    if env_fallback:
        env_val = os.environ.get(env_fallback, '').strip()
        if env_val:
            return env_val

    env_val = os.environ.get(key_name.upper(), '').strip()
    return env_val or None


def toggle_feature(tenant_slug: str, feature_key: str, enabled: bool):
    """Enable/disable a feature flag in vessel Runes.

    Args:
        tenant_slug: vessel slug
        feature_key: feature name (e.g. 'wealth_tapestry', 'email_notifications')
        enabled: True to enable, False to disable

    Raises:
        ValueError: if vessel_slug not found

    Returns:
        None
    """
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
