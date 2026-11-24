# Kotodama Changelog

All notable changes to Kotodama are documented here.
Format: [SemVer](https://semver.org/) — MAJOR.MINOR.PATCH

---

## [Unreleased] — 2026-06-08

### Added
- **Showcases page + student overview + ND (Phase 16, 2026-11-19)** — `/showcases` class-card dashboard (Stage menu), student summary strip/progress cards, ND step flows (`nd-steps.js`), ND-mode explanatory tooltip, `scripts/seed_showcases.py`, ND/mobile overflow fixes.
- **Showcases module (Phase 16)** — units, eligibility, showcase sign-up, streak/eligible points, staff override, class-summary/Attendance badges, student Profile cards and ND flow. See `vessel_engine/modules/showcases/MODULE.md`.
- **`scripts/hooks/pre-push`** — git hook that blocks `git push` on the parent repo if any submodule SHA doesn't exist on its remote. Prevents Render deploy failures caused by unresolvable submodule pointers. Self-installs via `git-clean.sh` on every session start.
- **`scripts/install-hooks.sh`** — one-shot hook installer for fresh clones.
- **`scripts/git-clean.sh`** — session-start script that eliminates git lock collisions. Stamps `.metadata_never_index` in every `.git` dir (blocks macOS Spotlight from holding lock files), kills `mds_stores`/`git maintenance` processes via `lsof`, disables `gc.auto` and `maintenance.auto` globally and per-repo, removes all `*.lock` files with retry, then prints `git status`.
- **`scripts/git-session.sh`** — source in any terminal session to export `GIT_OPTIONAL_LOCKS=0`, suppressing advisory locks on git read operations.
- **`GIT_WORKFLOW.md`** — AI coordination protocol: single-branch rule, mandatory commit→push→verify loop, parallel AI work rules, human manual deploy guide, end-of-session checklist, and commit message reference. Required reading for every AI session.
- **`/health` endpoint** — public route returning `{"ok": true, "git_sha": "<sha>"}` for deploy verification. Compare against `git rev-parse HEAD` to confirm production matches latest push.

### Fixed
- **macOS Spotlight lock collision** — `mds_stores` (PID surfaced as `com.apple` in `lsof`) was opening thousands of read handles on git object files inside `.git/modules/instances/bigyes/`, causing persistent `index.lock` conflicts on every git write operation. Fix: `.metadata_never_index` stamp files placed in all `.git` dirs via `git-clean.sh`.

### Changed
- `Claude.md` — added mandatory session-start commands (`bash scripts/git-clean.sh`, `git fetch origin`, `git status`, `git log`) and reference to `GIT_WORKFLOW.md`.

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

## [0.6.0] — 2026-06-05

### Fixed
- **Ensemble Room messaging delivers real inbox messages** — `/api/teacher/message` was a stub returning `{"ok": True}` without persisting anything. Replaced with full implementation: resolves class UUIDs to enrolled students, individual UUIDs to emails, deduplicates recipients, and calls `send_inbox_message()` for real inbox delivery with `is_read=0`.
- **Scraper auto-generates volunteer shift slots** — `scripts/scrape_bigyes.py` now creates 4 default slots (Door, Bar×2, House Manager) per scraped show. Added `_backfill_shift_slots()` that runs on every scraper invocation to fix pre-existing shows that were scraped before this fix.
- **Scraper ensures soft-delete columns exist** — `scratch_bigyes.py:scrape_classes()` wrote to `deleted_at`/`restorable_until` columns on production DBs that predate soft-delete. Added `_ensure_soft_delete_cols()` idempotent ALTER TABLE migration before the UPDATE statement.

### Added
- `_backfill_shift_slots(db, prefix)` — idempotent; detects shows with zero `{p}_volunteer_shifts` rows and creates the 4 standard slots
- `fetch_all` and `current_app` added to top-level `vessel_engine/routes.py` imports (required by new `/api/teacher/message` implementation)

### Changed
- `vessel_engine/routes.py:api_teacher_message()` — from 4-line stub to 77-line multi-target inbox delivery with class expansion and deduplication
- `scripts/scrape_bigyes.py:scrape_classes()` — calls `_ensure_soft_delete_cols()` before updating `deleted_at`/`restorable_until` columns
- `scripts/scrape_bigyes.py:scrape_shows()` — calls `_backfill_shift_slots()` at top; auto-generates 4 shift slots per new show

- Commits: `734ca3b`, `2bbe48f`, `872435e`

---

## [0.5.0] — 2026-06-05

### Added
- **Owner Multi-View Auto-Provisioning** — `_ensure_owner_client()` in `vessel_engine/routes.py` creates/updates a `{prefix}_clients` row for the owner so they can participate as any role
  - Switching to **Student** → sets `identity='student'`, `is_volunteer=1`, enrolls in every active class
  - Switching to **Teacher** → sets `identity='teacher'`, enrolled in every active class
  - Switching to **Stage Manager** → sets `identity='stage_manager'`
  - Called automatically by `/switch-view/<role>` for owners and stage managers
- **Owner Client Visibility Filter** — `_build_bigyes_context()` filters superadmin-emailed users from all_users / roster_json when the current viewer is not a superadmin; non-owner users never see owner-client rows in rosters, class pickers, or volunteer assignment lists
- **Email Redirect for Owner Testing** — `_resolve_recipient()` in `shared_backend/services/email_service.py` redirects emails sent to owner-aliased addresses to a real deliverable inbox
  - `OWNER_REAL_EMAIL` env var (default: `niimai@hotmail.com`)
  - `OWNER_EMAIL_ALIASES` env var (default: `admin@bigyes.com, admin@bigyes.local`)
- **Activity Seed Script** — `scripts/seed_bigyes_activity.py` populates attendance, challenges, challenge responses, ratings, shows, and volunteer shifts with realistic improv-flavoured data; supports targeted re-seed per table

### Changed
- **Profile route dynamic points breakdown** — `vessel_engine/routes.py:profile()` now queries real activity data from `{p}_attendance`, `{p}_challenge_responses`, `{p}_challenge_ratings`, and `{p}_volunteer_shifts`; passes `points_breakdown` context with per-activity counts, points, and progress bar widths
- **Challenge points scoring** — updated from `submissions × 15` to `submissions × 1 + wins × 10` in profile route
- **Student Profile nav** — BigYes sidebar + mobile tab "Profile" links fixed from `href="/"` to `href="/profile"`; dead Achievements/Settings nav items removed

### Fixed
- **Volunteer shift names showing codes in SM view** — stale seed data assigned synthetic `student_id='s2'` values that didn't match any `by_clients` UUID; re-seeded shifts with valid UUIDs
- **`UnboundLocalError` in `_ensure_owner_client` on role switch** — `import uuid as _uuid` was scoped inside the `else` branch (new-client creation) but `_uuid.uuid4()` was also called unconditionally in the enrollment loop for `student`/`teacher` roles; moved the import before the `if existing:` / `else:` block so `_uuid` is always available
- **`OperationalError: no such column: winner_email` / `is_resolved` on student view** — `api_class_challenge_responses` in `routes.py` created a barebones `{p}_challenges` table (only `id, class_id, difficulty, prompt, deployed_at, is_active`) that blocked `_ensure_challenge_schema()`'s full `CREATE TABLE IF NOT EXISTS` from ever running; replaced the ad-hoc table creation with a call to `_ensure_challenge_schema()` so all columns (`is_resolved`, `winner_email`, `winner_name`, `title`, `description`, `points`, etc.) are present regardless of which route initializes the table first

- Commits: pending

---
- Commits: pending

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

## [0.4.0] — 2026-06-04

### Added
- **BigYes Challenge System (full implementation)** — replaced all challenge stubs in `vessel_engine/routes.py` with real endpoints:
  - `GET /api/challenge/pending` — returns unresolved challenges with per-student acceptance/response/rating status
  - `POST /api/challenge/post` — teachers/stage managers post challenges (title, description, points)
  - `POST /api/challenge/accept` — students accept (starts 30s response window)
  - `POST /api/challenge/submit` — students submit response text (validates 30s window)
  - `GET /api/challenge/responses/<id>` — returns responses with favorite/rating counts
  - `POST /api/challenge/rate` — favorite a response (one rating per person per challenge)
  - `POST /api/challenge/resolve/<id>` — auto-resolve winner by most favorites (48h maturity check)
  - 4 new DB tables: `{p}_challenges`, `{p}_challenge_acceptances`, `{p}_challenge_responses`, `{p}_challenge_ratings`
- **Trophy / Achievement System (BigYes)** — 9 trophy definitions with automatic condition checking:
  - `TROPHY_DEFINITIONS` in `vessel_engine/db_helpers.py`: `first_yes`, `rising_star`, `improv_adept`, `improv_master`, `challenge_winner`, `crowd_favorite`, `social_butterfly`, `iron_will`, `dedicated`
  - `_check_and_award_trophies()` — evaluates all conditions on challenge submit or profile load
  - `GET /api/trophies` — student's earned trophies
  - `GET /api/trophies/all` — all definitions with earned counts
  - Dynamic trophy grid in `profile.html` rendered from server context
- **Student-to-Student/Teacher Messaging (BigYes)**:
  - `GET /api/student/contacts` — categorized list of messageable people (teachers + students, excludes self)
  - `POST /api/student/message/send` — send message via existing inbox infrastructure
  - `GET /api/student/messages/sent` — outbox view
  - "+" compose button in inbox modal with recipient dropdown, subject, body fields

### Changed
- **`instances/bigyes/templates/profile.html`** — removed entire `{% if mock_preview %}...{% endif %}` design mockup block; removed "Demo: toggle volunteer" button and its JS handler; replaced static badge tiles with live dynamic trophy grid from DB
- **Profile route** (`vessel_engine/routes.py:profile()`) — now passes `trophies` and `contacts_json` context variables; `mock_preview` parameter removed
- **Challenge JS** in `profile.html` — updated `renderAvailable()`, `loadChallenges()`, `acceptChallenge()`, `startLive()` to match new API shapes (uses `title`/`description`/`accepted`/`responded`/`total_responders`/`posted_by_name`/`points` instead of legacy `difficulty`/`prompt`/`class_title`/`status`)
- **Inbox modal** (`_inbox_modal.html`) — added "+" compose button in header with `composeMsg()` and `sendCompose()` functions

### Fixed
- `rate_challenge_response()` — replaced non-existent `(execute.IntegrityError, execute.OperationalError)` with proper broad exception catch
- `api_challenge_accept` and `api_challenge_submit` — added missing `from vessel_engine.db_helpers import _p, _db` imports in function scope
- Profile route — removed redundant `from vessel_engine.db_helpers import (...)` reimport that caused pylint warnings
