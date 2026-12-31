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

# "gated" marks whether a module's routes/UI actually check feature_enabled()
# today. Several long-standing features (wealth_tapestry, client_crud) are
# toggleable in the admin UI and treated as "core" (always-on, can't be
# unchecked) but are NOT entries here because nothing in code gates them off
# wealth_tapestry specifically has zero enforcement on finance.py routes —
# see areas/module-architecture.md in project memory for the full audit.
# Modules not yet migrated into vessel_engine/modules/ (shows, finances
# beyond wealth_tapestry, callboard/messaging, scene library, activity log,
# reports, classes/roster CRUD) are intentionally left out of this dict for
# now rather than given a misleading "gated: False" placeholder entry —
# they're always-on monolithic code with no feature flag of any kind yet,
# which is a different thing from "gated but defaulted on". They'll get a
# real entry here when they're actually migrated (see migration path in
# areas/module-architecture.md).
MODULES = {
    "challenges": {
        "name": "Challenges",
        "description": "Challenge posting, submission, and rating system",
        "archetypes": ["school", "performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
    "trophies": {
        "name": "Trophies",
        "description": "Achievement and trophy system",
        "archetypes": ["school", "performing_arts_school"],
        # Trophies' UI (profile.html trophy grid) and data have been live
        # for existing vessels regardless of this registry entry (it was
        # previously commented out here, which only affected this dict's
        # bookkeeping, not actual behavior — nothing read MODULES at
        # runtime). default_enabled=True preserves that existing behavior;
        # it does not newly turn anything on.
        "default_enabled": True,
        "gated": True,
    },
    "shifts": {
        "name": "Volunteer Shifts",
        "description": "Volunteer shift assignment, claiming, and roster management",
        "archetypes": ["school", "performing_arts_school"],
        # UPDATED 2026-11-08: the /volunteer-shifts and /backstage/volunteer-shifts
        # page views are now ALSO gated via @require_feature('shifts'), same as the
        # API endpoints — previously they were auth-only by design, which left them
        # reachable by direct URL on any vessel regardless of the Runes flag (found
        # via a real leak on ImprovazApp, which explicitly drops this feature).
        # default_enabled=True preserves existing behavior for vessels that already
        # have it on (e.g. BigYes) — this does not newly turn anything off for them.
        "default_enabled": True,
        "gated": True,
    },
    "messaging": {
        "name": "Messaging & Callboard",
        "description": (
            "Student/teacher P2P inbox, teacher bulk-message-to-class, and "
            "stage-manager/admin callboard blasts (vessel_engine/routes/comms.py)"
        ),
        "archetypes": ["school", "performing_arts_school"],
        # Fully built, functioning routes (comms.py) with ZERO @require_feature
        # gating anywhere in that file today — this entry only makes it a real
        # checkbox in the Conjure New Vessel modal and gets recorded into a
        # NEW vessel's Runes features config via provision(); it does NOT yet
        # enforce anything. default_enabled=True preserves existing live
        # behavior (BigYes etc. all have working messaging today, with no
        # features.messaging key in their Runes at all -- feature_enabled()
        # defaults missing keys to False, so gating comms.py's routes BEFORE
        # backfilling every existing vessel via `python scripts/enable_module.py
        # <slug> messaging` would silently 404 messaging for all of them.
        # Wiring real @require_feature('messaging') enforcement is a separate,
        # deliberate follow-up -- not done here. See SESSION_STATE.md
        # 2026-11-07 entry.
        "default_enabled": True,
        "gated": False,
    },
    # Always-on "core" features — not modules with their own routes/tables,
    # but existing admin-UI toggles (see kotodama_admin/routes.py's
    # CORE_FEATURES set) that this registry now also tracks for visibility.
    # wealth_tapestry has no actual code-level enforcement on finance.py —
    # flagged in areas/module-architecture.md as a future fix, not addressed
    # in this pass.
    "wealth_tapestry": {
        "name": "Finances",
        "description": "Financial tracking and reporting (core, always enabled)",
        "archetypes": ["school", "performing_arts_school"],
        "default_enabled": True,
        "gated": False,
        "core": True,
    },
    "class_tracker": {
        "name": "Class Tracker",
        "description": "Teacher session notes, per-student notes, and student self-evaluations",
        "archetypes": ["school", "performing_arts_school"],
        # New module, not yet enabled on any vessel. default_enabled=False
        # is correct here (unlike challenges/shifts/trophies above, which
        # default_enabled=True to preserve existing live behavior) — this
        # genuinely is a brand-new feature nobody has today. Enable it on
        # bigyes explicitly via `python scripts/enable_module.py bigyes
        # class_tracker` once ready, rather than flipping the default.
        "default_enabled": False,
        "gated": True,
    },
    "client_crud": {
        "name": "Client Management",
        "description": "Roster / client record management (core, always enabled)",
        "archetypes": ["school", "performing_arts_school"],
        "default_enabled": True,
        "gated": False,
        "core": True,
    },
    "showcases": {
        "name": "Showcases",
        "description": (
            "Showcase units per class, attendance-based eligibility, showcase "
            "sign-up, and streak/eligibility points"
        ),
        # Phase 16 (2026-11-19). Built for ImprovazApp; only offered to the
        # performing_arts_school archetype. Existing ImprovazApp vessels need
        # `python scripts/enable_module.py improvazilla showcases` (local + production).
        "archetypes": ["performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
    "promotions": {
        "name": "Promotions",
        "description": (
            "Staff-defined prizes that students win with Yes-And points on a random draw; "
            "winners get a ticket they can save or print"
        ),
        # Phase 17 (2026-11-20). Built for ImprovazApp; only offered to the
        # performing_arts_school archetype. Existing ImprovazApp vessels need
        # `python scripts/enable_module.py improvazilla promotions` (local + production).
        "archetypes": ["performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
    "trophy_scheme": {
        "name": "Trophy scheme",
        "description": (
            "Points-bearing trophy catalog: classes, streaks, Iron Attendance, showcases and "
            "challenges, each awarded once; replaces the classic trophy loop on that vessel"
        ),
        # Phase 18.2/18.3 (2026-11-23). Built for ImprovazApp; only offered to the
        # performing_arts_school archetype. Existing ImprovazApp vessels need
        # `python scripts/enable_module.py improvazilla trophy_scheme` (local + production);
        # enabling takes a one-time baseline so nobody is back-paid for past progress.
        "archetypes": ["performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
    "multi_branch": {
        "name": "Several branches",
        "description": "Several branches (DojoDesk: dojos) inside one vessel: members train in one or more, managers run the ones assigned to them",
        # Phase 22.1 (2026-12-16). Built for DojoDesk. Existing vessels need
        # `python scripts/enable_module.py <slug> multi_branch` (local + production).
        "archetypes": ["dojo"],
        "default_enabled": True,
        "gated": True,
    },
    "self_checkin": {
        "name": "Self check-in",
        "description": "Students check themselves in to class with a teacher-shown 4-digit code, inside a window around class time",
        # Phase 18.7 (2026-11-24). ImprovazApp only. Existing vessels need
        # `python scripts/enable_module.py improvazilla self_checkin` (local + production).
        "archetypes": ["performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
    "confessions": {
        "name": "Confessions",
        "description": "Anonymous visitor texts projected on a screen, with a hide control",
        "archetypes": [],
        "default_enabled": False,
        "gated": True,
    },
    "shows": {
        "name": "Shows",
        "description": "Show scheduling, cast assignment, and ticket tiers",
        # Deliberately NOT "school" here, unlike every other entry above —
        # this is the headline distinction performing_arts_school exists
        # for (areas/module-architecture.md): plain school/dojo/gym never
        # offer shows at all, it isn't just toggled off. BigYes is the one
        # live exception: it's archetype=school but has shipped shows since
        # before the module system existed (default_enabled=True below
        # preserves that regardless of this list — nothing reads
        # "archetypes" at runtime yet; it's metadata for 14.3's picker).
        # Not retroactively relabeling BigYes as performing_arts_school —
        # out of scope for this migration, flagged in module-architecture.md.
        "archetypes": ["performing_arts_school"],
        "default_enabled": True,
        "gated": True,
    },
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
