"""Module registry and feature gate system.

Maintains module metadata, feature availability checks, and provides the
@require_feature decorator for route protection.
"""
from functools import wraps
from flask import g, abort
from shared_backend.services.tenant_service import get_tenant_config


# ── Module Registry ────────────────────────────────────────────────────────
# Each module defines a MODULE_ID and DEFAULT_CONFIG in its __init__.py.
# The registry maps features to their metadata.

MODULES = {
    # "challenges": {
    #     "name": "Challenges",
    #     "description": "Challenge posting, submission, and rating system",
    #     "archetypes": ["school"],
    #     "default_enabled": True,
    # },
    # "trophies": {
    #     "name": "Trophies",
    #     "description": "Achievement and trophy system",
    #     "archetypes": ["school"],
    #     "default_enabled": True,
    # },
}


def feature_enabled(tenant: dict, feature_id: str) -> bool:
    """Check if a feature is enabled for the vessel.

    Reads the feature flag from vessel Runes (encrypted config).
    Returns False if the feature is absent (safe default).

    Args:
        tenant: vessel dict (requires 'runes' or 'config' key)
        feature_id: module identifier (e.g. 'challenges', 'payments')

    Returns:
        bool: True if feature is enabled, False otherwise
    """
    if not tenant:
        return False

    config = get_tenant_config(tenant)
    features = config.get("features", {})
    return features.get(feature_id, False)


def require_feature(feature_id: str):
    """Decorator to gate a route by feature availability.

    When a route is protected with @require_feature('feature_name'),
    it returns HTTP 404 (Not Found) if the feature is not enabled in
    the vessel's Runes, preventing accidental feature leaks.

    Args:
        feature_id: module identifier to check

    Usage:
        @vessel_bp.route('/challenges')
        @require_feature('challenges')
        def challenges():
            ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not feature_enabled(g.tenant, feature_id):
                # Return 404 so disabled features are invisible
                abort(404)
            return func(*args, **kwargs)
        return wrapper
    return decorator
