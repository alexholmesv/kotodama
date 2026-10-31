"""Feature module: shows.

Show CRUD (with default volunteer shifts and optional cast), show types, and
persisted ticket tiers. Migrated out of monolithic vessel_engine/routes/bigyes.py
+ routes/bigyes_ticket_tiers.py + the one show-types route that had been left
in routes/roster.py — Phase 14.2, the dry run for migrating a real,
non-trivial feature per areas/module-architecture.md (project memory).

default_enabled=True for BigYes (preserves existing live behavior exactly —
BigYes has shipped shows since before the module system existed). Available
and togglable per-vessel for the new performing_arts_school archetype (Phase
14.1); never offered at all for plain school/dojo/gym archetypes.
"""
from vessel_engine.modules.shows.db import _ensure_shows_schema, _ensure_ticket_tier_schema
# Import routes to trigger @vessel_bp.route decorators and register HTTP endpoints
import vessel_engine.modules.shows.routes  # noqa: F401

MODULE_ID = "shows"

DEFAULT_CONFIG = {}


def run_migrations(tenant):
    """Initialize shows + ticket-tiers schema for this vessel.

    Creates show_types/shows/show_cast/ticket_tiers tables if absent
    (additive, idempotent) — same convention as challenges/trophies/
    class_tracker. Safe to call on a vessel that already has these tables
    (e.g. BigYes, where they predate the module system).

    Args:
        tenant: vessel dict (requires 'vessel_slug', 'vessel_db_path')
    """
    _ensure_shows_schema(tenant)
    _ensure_ticket_tier_schema(tenant)
