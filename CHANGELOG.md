# Kotodama Changelog

All notable changes to Kotodama are documented here.
Format: [SemVer](https://semver.org/) — MAJOR.MINOR.PATCH

---

## [0.3.0] — 2026-06-04

### Added
- **Force-Clean Redeploy via Conjure Modal** — "Redeploy Existing Vessel" checkbox in the Conjure form (red warning style); opt-in clean + reprovision when vessel folder already exists
- **File Upload Restore** — vessel_restore route now accepts `.7z` file upload (multipart/form-data); saves to `backups/[slug]/` with timestamp and immediately extracts via `restore_vessel()`
- **py7zr Integration** — `vessel_backup_restore.py` now uses pure-Python `py7zr` for all archive operations; eliminates system `7z` binary dependency; works in venv and on Render without binary install

### Changed
- `provision()` accepts optional `force_clean` flag; when `True`, cleans existing instance folder before reprovisioning from archetype
- `conjure_vessel()` route passes `force_clean` to `provision()` and logs the flag to `platform_audit_log`
- `vessel_restore()` route handles both uploaded file and dropdown-selected backup paths

### Fixed
- `FileExistsError` on redeploy blocked re-provisioning without manual DB edits or SSH; resolved by opt-in force-clean path

- Commits: `3a04fff`

---

## [0.2.0] — 2026-06-04

### Added
- **Vessel Backup/Restore/Redeploy System** — new `vessel_backup_restore.py` module with `backup_vessel()`, `restore_vessel()`, `clean_vessel()`, `list_backups()`
- **Scrying Pool backup UI** — three new admin routes and templates: `vessel_backup.html`, `vessel_restore.html`, `vessel_redeploy.html`
- **Vessel detail action buttons** — 📦 Backup, ↑ Restore, ⚡ Redeploy in `vessel_detail.html`
- **`scripts/export_vessel_data.py`** — standalone export utility for vessel data snapshots
- **`--force-clean` flag** on `scripts/provision_new_instance.py` for safe reprovisioning via CLI
- **`vessel_engine/skiils.py`** — skills scaffolding module

### Changed
- Architecture.md updated with backup/restore system documentation and `.7z` archive format spec

- Commits: `1bdfe44`, `c98585d`

---

## [0.1.1] — 2026-06-04

### Fixed
- **Bulk Upload IntegrityError on Soft-Deleted Email Collision** — added `revive_and_overwrite_soft_deleted_client()` to `db_helpers.py` as a secondary interception layer
  - When `create_client()` raises `IntegrityError`, handler now locates soft-deleted row by email and performs atomic `UPDATE` clearing `deleted_at` + `restorable_until`, forcing `is_active = 1`, overwriting `full_name` / `role_type` / `identity` from CSV row
  - Both JSON and file-upload paths in `api_person_bulk_upload` updated
  - Platform `persons` row mirrored via `revive_soft_deleted_person()` on revival
  - Active-record collisions (no soft-deleted row found) still skip as before

- Commit: `f54b3ec`

---

## [0.1.0] — 2026-06-04

### Added
- **Soft-Delete Revival on Email Collision** — automatic account revival when email collision occurs during single-form or bulk CSV/JSON user creation
  - Platform-level (`database.py`): `_ensure_soft_delete_cols_platform()` idempotently adds `deleted_at` and `restorable_until` columns to `persons` table; `revive_soft_deleted_person(email)` clears soft-delete flags
  - Vessel-level (`vessel_engine/db_helpers.py`): `revive_soft_deleted_client(tenant, email)` clears soft-delete flags on `{prefix}_clients` row, returns client ID for reuse
  - `/clients/new` (single form): checks for soft-deleted by email, revives both platform + vessel level, updates record with new `name`/`role_type`/`identity`
  - `/api/person/bulk-upload`: same collision-detection logic, syncs all fields, sets `is_active=1`, handles password hash via `_bulk_apply_password`
  - E-mail addresses reusable after 24-hour soft-delete window expires; no hard-delete penalty
- **BigYes checkbox UI overhaul** — submodule updated with checkbox component redesign

- Commits: `795e60b`, `e25497e`, `d8a0c5f`

---

## [0.0.1] — 2026-06-04

### Fixed
- **Classes & Cohorts Calendar** — Restored week/month calendar views in BigYes instance
  - Route `vessel_engine/routes.py:classes()` was incomplete; missing calendar context variables
  - Added full calendar builder supporting both week view (default) and month view
  - Query param parsing: `?view=month`, `?week_start=YYYY-MM-DD`, `?month_start=YYYY-MM-DD`
  - Transform active classes into session display objects (title, time, enrolled count)
  - Build 7-day week grid with navigation (prev/next week, today button)
  - Build 6-week month grid with adjacent month dates (grayed out)
  - Proper date calculations using native Python datetime (handles year boundaries)
  - Calendar now renders correctly in `instances/bigyes/templates/classes.html`

- Commit: `e985277`

---

## [Unreleased]

### Added

### Changed

### Fixed

### Removed
