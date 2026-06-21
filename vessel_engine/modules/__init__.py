"""Vessel feature modules system.

Each module encapsulates a discrete feature: database functions, routes,
and tests. Modules are gated by feature flags in vessel Runes.
"""
from vessel_engine.modules._registry import (
    MODULES,
    feature_enabled,
    require_feature,
)

__all__ = [
    "MODULES",
    "feature_enabled",
    "require_feature",
]
