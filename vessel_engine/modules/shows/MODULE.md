# Shows Module

## Overview

Show CRUD (with default volunteer shifts and optional cast), show types, and
persisted ticket tiers. Migrated out of monolithic `vessel_engine/routes/bigyes.py`
+ `routes/bigyes_ticket_tiers.py` + one show-types route left behind in
`routes/roster.py` since Phase 2's original route split. This was Phase 14.2's
dry run for migrating a real, non-trivial feature out of monolithic code — see
`areas/module-architecture.md` in project memory for the full design.

**Module ID**: `shows`

## Runes Configuration

BigYes already has this module on (`default_enabled: True` in the registry —
preserves existing live behavior; BigYes shipped shows before the module
system existed, so nothing changes there). For a new vessel that wants it
off, or to explicitly (re-)enable it:

```bash
python scripts/enable_module.py <vessel_slug> shows
```

Rune flags written during enable:

```json
{
  "features": {
    "shows": true
  }
}
```

No module-specific config beyond the feature flag — `DEFAULT_CONFIG` is empty.

## Archetype availability

Available and togglable per-vessel for the `performing_arts_school` archetype
(Phase 14.1). Never offered at all for plain `school`/`dojo`/`gym` archetypes
— this is the headline distinction the archetype work exists for (see
`module-architecture.md`).

## Database Schema

Four tables, all additive `CREATE TABLE IF NOT EXISTS`, idempotent:

- **`{prefix}_show_types`** — lookup table (title, poster_url, description).
- **`{prefix}_shows`** — the show itself (title, day, time, show_type_id,
  date, cost, capacity, tickets_sold, revenue_override).
- **`{prefix}_show_cast`** — many-to-many show↔performer (client) join table.
- **`{prefix}_ticket_tiers`** — persisted ticket tiers (label, tier_type,
  quantity, unit_price), FK'd to `shows`. Phase 6.12b; field names match what
  `admin.html`'s Show Costs & Fees drawer sends/reads.

**Schema creation convention**: `_ensure_shows_schema()`/`_ensure_ticket_tier_schema()`
run before every write (`create_show`, `update_show`, `delete_show`,
`delete_all_shows`, and all ticket-tier writes/reads) — same self-healing
pattern as `challenges`/`trophies`. **Read functions on the shows side**
(`get_shows`, `get_show`, `get_show_types`) keep the original `_table_exists`
guard instead and return an empty result rather than create anything — this
matters because `finance.py`/`settings.py`/`context.py` call these from
shared dashboard code that runs for every vessel; gating those call sites
with `feature_enabled(tenant, 'shows')` (done as part of this migration) is
what actually keeps a shows-disabled vessel's tables from ever being created,
not the DB function itself.

**`volunteer_shifts` dependency**: `create_show()`/`delete_show()`/
`delete_all_shows()` touch `{prefix}_volunteer_shifts` too (default shift
roles created per show; cleared on delete) — that table is owned by the
`shifts` module and still created unconditionally in `db_init.py`. SQLite
doesn't validate FK targets at `CREATE TABLE` time, so this is safe even for
a vessel where `shows` is disabled (the table just stays empty, since
nothing inserts into it without `create_show()` running first).

## API Routes

All routes gated with `@require_feature('shows')`.

| Method | Path | Handler |
|--------|------|---------|
| GET | `/backstage/shows` | `backstage_shows()` |
| GET | `/api/backstage/shows` | `api_shows_list()` |
| GET | `/api/show-types` | `api_show_types()` |
| POST | `/api/show/create` | `api_show_create()` |
| POST | `/api/show/update/<show_id>` | `api_show_update()` |
| POST | `/api/show/delete/<show_id>` | `api_show_delete()` |
| POST | `/api/shows/delete-all` | `api_shows_delete_all()` |
| GET | `/api/show/<show_id>/finances` | `api_show_finances()` (stub) |
| POST | `/api/show/<show_id>/finances/fee` | `api_show_finances_fee()` (stub) |
| POST | `/api/finances/fee/delete/<fee_id>` | `api_finances_fee_delete()` (stub) |
| GET | `/api/show/<show_id>/ticket-tiers` | `api_show_ticket_tiers()` |
| POST | `/api/show/<show_id>/ticket-tiers/add` | `api_show_ticket_tiers_add()` |
| POST | `/api/show/ticket-tier/<tier_id>/update` | `api_show_ticket_tier_update()` |
| POST | `/api/show/ticket-tier/<tier_id>/delete` | `api_show_ticket_tier_delete()` |

## Nav gating

`partials/_sidebar.html`'s `/backstage/shows` link is wrapped in
`feature_enabled(g.tenant, 'shows')` as part of this migration (same
nav+route dual-gating convention as the `shifts` fix in the Phase 5.11
registry pass) — a shows-disabled vessel never sees a dead link.

## DB Functions

**Schema & initialization:**
- `_ensure_shows_schema(tenant)` — create show_types/shows/show_cast, additive
- `_ensure_ticket_tier_schema(tenant)` — create ticket_tiers, additive

**Show types:**
- `get_show_types(tenant)` → list[dict]

**Shows:**
- `get_shows(tenant, upcoming_only=False)` → list[dict]
- `get_show(tenant, show_id)` → dict | None
- `create_show(tenant, title, day=None, time=None, show_type_id=None, date=None, cost=None, capacity=0, cast_ids=None)` → show_id
- `update_show(tenant, show_id, **fields)` → None
- `delete_show(tenant, show_id)` → None
- `delete_all_shows(tenant)` → int (count deleted)

**Ticket tiers:**
- `get_ticket_tiers(tenant, show_id)` → list[dict]
- `get_ticket_tier(tenant, tier_id)` → dict | None
- `add_ticket_tier(tenant, show_id, label, tier_type, quantity, unit_price)` → dict
- `update_ticket_tier(tenant, tier_id, **fields)` → bool
- `delete_ticket_tier(tenant, tier_id)` → bool
- `delete_ticket_tiers_for_show(tenant, show_id=None)` → None

## Testing

```bash
pytest vessel_engine/modules/shows/tests/ -v
pytest tests/test_ticket_tiers.py -v   # pre-existing real integration coverage, import path updated
```

`modules/shows/tests/` holds placeholder tests (same convention as
`class_tracker` when it was new). The real, substantial coverage for this
module already exists at the top-level `tests/test_ticket_tiers.py` (21
tests, Phase 6.12b) — its import statement was updated to the new
`vessel_engine.modules.shows.db` location as part of this migration, nothing
else about it changed.
