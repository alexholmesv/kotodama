# MASTER_PLAN.md — Kotodama Refactor & Architecture Buildout
# Read AI_LAWS.md before reading this file.
# Read SESSION_STATE.md to find the current microstep.
#
# MICROSTEP SIZING RULE:
# Every microstep must be completable in a single AI response (~250 lines max of new/modified code).
# If a step grows beyond that during execution, split it and update this file before continuing.
#
# STATUS MARKERS: [ ] pending  [x] complete  [~] in progress  [!] blocked

---

## Phase 1 — Decompose `vessel_engine/db/` (Backend Domain Split)

**Goal**: Break `vessel_engine/db_helpers.py` (3,104 lines) into domain modules.
**Strategy**: Move-first, clean-second. Step 1.x moves functions. Step 1.x+1 applies comment standard.
**Risk**: Low — additive. `db/__init__.py` re-exports everything for backward compat.
**Model**: Mid-tier for moves (multi-file), cheapest for doc passes.

### Pre-phase verification
- [ ] 1.0 Run `pytest tests/ -x -q` — confirm baseline passes. Record result in SESSION_STATE.md.
  - Files to read: none
  - Command: `cd instances/bigyes && pytest ../../tests/ -x -q 2>&1 | tail -20`
  - Verification: all tests pass (or known failures are documented)

### Create structure
- [ ] 1.1 Create `vessel_engine/db/` directory with empty `__init__.py` and subdirectory `bigyes/`.
  - Files to create: `vessel_engine/db/__init__.py`, `vessel_engine/db/bigyes/__init__.py`
  - Content: empty (just the directory structure)
  - Verification: `ls vessel_engine/db/` shows the structure
  - Commit: `phase(1.1): scaffold vessel_engine/db/ directory structure`

### Roster domain
- [ ] 1.2 Create `vessel_engine/db/roster.py` — move all client/trainer/person functions.
  - Source lines in db_helpers.py: `get_clients`, `get_client`, `create_client`, `update_client`,
    `get_trainers`, `create_trainer`, `get_clients_as_users`, `update_client_extended`,
    `soft_delete_members_bulk`, `restore_bulk`, `revive_soft_deleted_client`,
    `revive_and_overwrite_soft_deleted_client`
  - Also move: `_db`, `_p` helpers (they go into `vessel_engine/db/_helpers.py`, shared)
  - Files to read first: `vessel_engine/db_helpers.py` lines 1-100 (helpers), 32-76 (clients), 77-108 (trainers), 836-928 (extended), 419-586 (soft delete)
  - Verification: `python -c "from vessel_engine.db.roster import get_clients; print('ok')"`
  - Commit: `phase(1.2): move roster CRUD to vessel_engine/db/roster.py`

- [ ] 1.3 Apply comment standard to `vessel_engine/db/roster.py`.
  - Model: cheapest available
  - Task: add/revise docstrings per AI_LAWS.md Section 4. No logic changes.
  - Verification: read the file top-to-bottom, confirm every function has a compliant docstring
  - Commit: `phase(1.3): apply comment standard to db/roster.py`

### Schedule domain
- [ ] 1.4 Create `vessel_engine/db/schedule.py` — move classes/attendance/belt/terms functions.
  - Source: `get_classes`, `get_class`, `create_class`, `update_class`, `get_schedule_by_day`,
    `record_attendance`, `get_attendance`, `get_belt_promotions`, `record_promotion`,
    `get_belt_distribution`, `get_client_current_belt`, `get_terms`, `upsert_term`,
    `seed_default_terms`, `_ensure_terms_schema`, `get_weekly_calendar`,
    `get_attendance_for_class`, `get_attendance_stats`, `get_enrolled_members_for_class`
  - Files to read first: db_helpers.py lines 123-280 (attendance/belt/terms), 225-280 (classes), 1120-1210 (calendar/enrolled)
  - Verification: `python -c "from vessel_engine.db.schedule import get_classes; print('ok')"`
  - Commit: `phase(1.4): move schedule/attendance/belt CRUD to vessel_engine/db/schedule.py`

- [ ] 1.5 Apply comment standard to `vessel_engine/db/schedule.py`.
  - Model: cheapest available
  - Commit: `phase(1.5): apply comment standard to db/schedule.py`

### Finance domain
- [ ] 1.6 Create `vessel_engine/db/finance.py` — move ledger/payments/KPI functions.
  - Source: `get_ledger`, `create_ledger_entry`, `get_financial_kpi`, `get_dashboard_stats`,
    `get_member_payments`, `create_member_payment`, `mark_payment_status`,
    `mark_member_payment_status`, `get_payment_summary_kpi`, `get_clients_with_payment_info`,
    `create_expense`, `get_expenses`, `get_recurring_expenses_summary`, `get_reporting_kpi`,
    `_payment_table_exists`, `_ledger_table` helper
  - Files to read first: db_helpers.py lines 336-410 (ledger/KPI), 929-1120 (payments), 1356-1651 (expenses/reporting)
  - Verification: `python -c "from vessel_engine.db.finance import get_ledger; print('ok')"`
  - Commit: `phase(1.6): move finance/payments/KPI CRUD to vessel_engine/db/finance.py`

- [ ] 1.7 Apply comment standard to `vessel_engine/db/finance.py`.
  - Model: cheapest available
  - Commit: `phase(1.7): apply comment standard to db/finance.py`

### Communications domain
- [ ] 1.8 Create `vessel_engine/db/comms.py` — move inbox/messaging functions.
  - Source: `send_inbox_message`, `get_inbox_messages`, `get_inbox_unread_count`,
    `mark_inbox_message_read`, `add_inbox_reply`, `_ensure_inbox_schema`
  - Files to read first: db_helpers.py lines 1212-1355
  - Verification: `python -c "from vessel_engine.db.comms import get_inbox_messages; print('ok')"`
  - Commit: `phase(1.8): move inbox/messaging CRUD to vessel_engine/db/comms.py`

- [ ] 1.9 Apply comment standard to `vessel_engine/db/comms.py`.
  - Model: cheapest available
  - Commit: `phase(1.9): apply comment standard to db/comms.py`

### Activity domain
- [ ] 1.10 Create `vessel_engine/db/activity.py` — move audit log, callboard, email log functions.
  - Source: `log_action`, `get_activity_log`, `save_callboard_log`, `get_callboard_logs`,
    `get_callboard_log_detail`, `get_inbox_activity`, `get_email_logs`, `save_email_log`,
    `get_email_templates`, `upsert_email_template`
  - Files to read first: grep db_helpers.py for these function names to find line numbers
  - Verification: `python -c "from vessel_engine.db.activity import log_action; print('ok')"`
  - Commit: `phase(1.10): move activity/audit/email-log CRUD to vessel_engine/db/activity.py`

- [ ] 1.11 Apply comment standard to `vessel_engine/db/activity.py`.
  - Model: cheapest available
  - Commit: `phase(1.11): apply comment standard to db/activity.py`

### BigYes domain
- [ ] 1.12 Create `vessel_engine/db/bigyes/shows.py` — shows and show types.
  - Source: `get_show_types`, `get_shows`, `create_show`, `update_show`, `delete_show`, `delete_all_shows`
  - Files to read first: db_helpers.py lines 587-675
  - Verification: `python -c "from vessel_engine.db.bigyes.shows import get_shows; print('ok')"`
  - Commit: `phase(1.12): move BigYes shows CRUD to vessel_engine/db/bigyes/shows.py`

- [ ] 1.13 Create `vessel_engine/db/bigyes/shifts.py` — volunteer shifts.
  - Source: `get_shifts`, `assign_shift`, `respond_shift`, `get_student_shifts`,
    `_ensure_shift_status_col`, `_ensure_bar_slots`
  - Files to read first: db_helpers.py lines 676-835
  - Verification: `python -c "from vessel_engine.db.bigyes.shifts import get_shifts; print('ok')"`
  - Commit: `phase(1.13): move BigYes shifts CRUD to vessel_engine/db/bigyes/shifts.py`

- [ ] 1.14 Create `vessel_engine/db/bigyes/challenges.py` — full challenge lifecycle.
  - Source: `get_pending_challenges`, `get_all_challenges`, `post_challenge`, `accept_challenge`,
    `submit_challenge_response`, `get_challenge_responses`, `rate_challenge_response`,
    `resolve_challenge_winner`, `close_challenge`, `delete_challenge`, `_ensure_challenge_schema`
  - Files to read first: db_helpers.py lines 1652-2238
  - Verification: `python -c "from vessel_engine.db.bigyes.challenges import get_all_challenges; print('ok')"`
  - Commit: `phase(1.14): move BigYes challenges CRUD to vessel_engine/db/bigyes/challenges.py`

- [ ] 1.15 Create `vessel_engine/db/bigyes/trophies.py` — trophy/achievement system.
  - Source: `get_student_trophies`, `get_all_trophies`, `_check_and_award_trophies`,
    `_ensure_trophy_schema` and remaining functions after line 2239
  - Files to read first: db_helpers.py from line 2239 to end
  - Verification: `python -c "from vessel_engine.db.bigyes.trophies import get_all_trophies; print('ok')"`
  - Commit: `phase(1.15): move BigYes trophies CRUD to vessel_engine/db/bigyes/trophies.py`

### Backward-compat shim + shared helpers
- [ ] 1.16 Create `vessel_engine/db/_helpers.py` — shared private helpers.
  - Move: `_db(tenant)`, `_p(tenant)`, `_ledger_table(tenant)`, `_table_exists`, `_ensure_soft_delete_cols`
  - These are imported by all domain modules above
  - Verification: all domain modules still import cleanly
  - Commit: `phase(1.16): extract shared DB helpers to vessel_engine/db/_helpers.py`

- [ ] 1.17 Build `vessel_engine/db/__init__.py` — full re-export shim.
  - Import and re-export every public function from all domain modules
  - Goal: `from vessel_engine.db_helpers import get_clients` still works via the shim
  - Files to read: all new domain modules created in 1.2–1.15
  - Verification: `python -c "from vessel_engine.db import get_clients, get_ledger, log_action; print('ok')"`
  - Commit: `phase(1.17): build backward-compat re-export shim in vessel_engine/db/__init__.py`

### Phase 1 close
- [ ] 1.18 Update all existing imports from `vessel_engine.db_helpers` to `vessel_engine.db`.
  - Command: `grep -rn "from vessel_engine.db_helpers\|from vessel_engine import db_helpers" --include="*.py" .`
  - Update each reference. The shim means this is low-risk but clean imports are better.
  - Verification: `python -c "from app import create_app; app = create_app(); print('ok')"`
  - Commit: `phase(1.18): update imports from db_helpers to vessel_engine.db throughout`

- [ ] 1.19 Run full test suite. Fix any breakage before proceeding to Phase 2.
  - Command: `pytest tests/ -x -q`
  - Verification: all tests pass
  - Commit: `phase(1.19): Phase 1 complete — db decomposition verified`

---

## Phase 2 — Decompose `vessel_engine/routes/` (Route Blueprint Split)

**Goal**: Break `vessel_engine/routes.py` (4,768 lines) into feature-scoped route modules.
**Strategy**: Same as Phase 1 — move first, clean second. vessel_bp stays one Blueprint.
**Risk**: Medium — Blueprint wiring requires care. Test each sub-module import before moving on.
**Model**: Mid-tier for moves, cheapest for doc passes.

### Pre-phase verification
- [ ] 2.0 Confirm Phase 1 is complete and tests pass. Read SESSION_STATE.md.

### Create structure
- [ ] 2.1 Create `vessel_engine/routes/` package.
  - Files to create: `vessel_engine/routes/__init__.py` (defines `vessel_bp`), empty module files
  - Move `vessel_bp = Blueprint('vessel', __name__)` from `routes.py` into `routes/__init__.py`
  - Module files (empty stubs): `auth.py`, `roster.py`, `schedule.py`, `finance.py`,
    `comms.py`, `settings.py`, `bigyes.py`
  - Verification: `python -c "from vessel_engine.routes import vessel_bp; print(vessel_bp.name)"`
  - Commit: `phase(2.1): scaffold vessel_engine/routes/ package`

### Auth routes
- [ ] 2.2 Move auth routes → `vessel_engine/routes/auth.py`.
  - Source: `login`, `logout`, `forgot_password`, `reset_password`, `set_locale`
  - Also move: `_actor()` helper
  - Source lines: routes.py 70-90 (actor), 229-508 (auth/locale routes)
  - Verification: `python -c "from vessel_engine.routes.auth import login; print('ok')"`
  - Commit: `phase(2.2): move auth routes to vessel_engine/routes/auth.py`

- [ ] 2.3 Apply comment standard to `routes/auth.py`. Model: cheapest.
  - Commit: `phase(2.3): apply comment standard to routes/auth.py`

### Roster routes
- [ ] 2.4 Move roster routes → `vessel_engine/routes/roster.py`.
  - Source: `clients`, `client_new`, `client_edit`, `trainers`, `trainer_new`, `trainer_edit`
  - Also: bulk upload, soft-delete, restore endpoints
  - Source lines: routes.py 575-759 (clients/trainers) + bulk ops (search for bulk/restore)
  - Verification: `python -c "from vessel_engine.routes.roster import clients; print('ok')"`
  - Commit: `phase(2.4): move roster routes to vessel_engine/routes/roster.py`

- [ ] 2.5 Apply comment standard to `routes/roster.py`. Model: cheapest.
  - Commit: `phase(2.5): apply comment standard to routes/roster.py`

### Schedule routes
- [ ] 2.6 Move schedule routes → `vessel_engine/routes/schedule.py`.
  - Source: `attendance`, `classes`, `class_new`, `class_edit`, `belt_system`,
    `belt_history`, `belt_promote`
  - Source lines: routes.py 764-1185
  - Verification: `python -c "from vessel_engine.routes.schedule import attendance; print('ok')"`
  - Commit: `phase(2.6): move schedule/attendance/belt routes to vessel_engine/routes/schedule.py`

- [ ] 2.7 Apply comment standard to `routes/schedule.py`. Model: cheapest.
  - Commit: `phase(2.7): apply comment standard to routes/schedule.py`

### Finance routes
- [ ] 2.8 Move finance routes → `vessel_engine/routes/finance.py`.
  - Source: `financials`, `financial_new`, `payment_new`, `payment_mark`,
    `member_mark_payment`, `api_message_unpaid`, `reporting`, `reporting_expense_new`
  - Source lines: routes.py 1190-1400
  - Verification: `python -c "from vessel_engine.routes.finance import financials; print('ok')"`
  - Commit: `phase(2.8): move finance/payments/reporting routes to vessel_engine/routes/finance.py`

- [ ] 2.9 Apply comment standard to `routes/finance.py`. Model: cheapest.
  - Commit: `phase(2.9): apply comment standard to routes/finance.py`

### Communications routes
- [ ] 2.10 Move comms routes → `vessel_engine/routes/comms.py`.
  - Source: all inbox, messaging, callboard, email log, and email template routes
  - Search: `grep -n "inbox\|callboard\|email_log\|email_template\|messaging" vessel_engine/routes.py`
  - Verification: `python -c "from vessel_engine.routes.comms import *; print('ok')"`
  - Commit: `phase(2.10): move comms/inbox/callboard routes to vessel_engine/routes/comms.py`

- [ ] 2.11 Apply comment standard to `routes/comms.py`. Model: cheapest.
  - Commit: `phase(2.11): apply comment standard to routes/comms.py`

### Settings routes
- [ ] 2.12 Move settings routes → `vessel_engine/routes/settings.py`.
  - Source: `profile`, `switch_role`, `switch_view`, `activity_log`, `terms` routes
  - Also: `_can_switch_view`, `_ensure_owner_client` helpers
  - Source lines: routes.py 1401-1570 (role/view switch) + profile + activity
  - Verification: `python -c "from vessel_engine.routes.settings import *; print('ok')"`
  - Commit: `phase(2.12): move profile/settings/role-switch routes to vessel_engine/routes/settings.py`

- [ ] 2.13 Apply comment standard to `routes/settings.py`. Model: cheapest.
  - Commit: `phase(2.13): apply comment standard to routes/settings.py`

### BigYes routes
- [ ] 2.14 Move BigYes-specific routes → `vessel_engine/routes/bigyes.py`.
  - Source: all backstage, callboard, ensemble_room, challenges, trophies, shifts, shows,
    performers, scene_library routes
  - Search: `grep -n "backstage\|ensemble\|challenge\|trophy\|shift\|show\|performer\|scene" vessel_engine/routes.py`
  - Also move: `_build_bigyes_context` (the 120-line context builder currently at line 103)
  - Verification: `python -c "from vessel_engine.routes.bigyes import *; print('ok')"`
  - Commit: `phase(2.14): move BigYes-specific routes to vessel_engine/routes/bigyes.py`

- [ ] 2.15 Apply comment standard to `routes/bigyes.py`. Model: cheapest.
  - Commit: `phase(2.15): apply comment standard to routes/bigyes.py`

### Wire everything together
- [ ] 2.16 Build `vessel_engine/routes/__init__.py` — import all sub-modules so routes register.
  - Pattern: each sub-module does `from vessel_engine.routes import vessel_bp` and decorates with it
  - `__init__.py` imports each sub-module to trigger registration
  - Verification: `python -c "from vessel_engine.routes import vessel_bp; print(len(vessel_bp.deferred_functions), 'deferred registrations')"`
  - Commit: `phase(2.16): wire all route sub-modules in vessel_engine/routes/__init__.py`

- [ ] 2.17 Update `app.py` import from `vessel_engine.routes` (no change needed if __init__ exports vessel_bp).
  - Verification: `python -c "from app import create_app; app = create_app(); print('ok')"`
  - Commit: `phase(2.17): verify app factory imports resolve after routes decomposition`

### Extract context builder
- [ ] 2.18 Create `vessel_engine/context.py` — extract `_build_bigyes_context` and any other
  vessel context builder functions from routes.
  - Move out of `routes/bigyes.py` into `vessel_engine/context.py`
  - Update import in `routes/bigyes.py`
  - Verification: `python -c "from vessel_engine.context import _build_bigyes_context; print('ok')"`
  - Commit: `phase(2.18): extract vessel context builders to vessel_engine/context.py`

### Phase 2 close
- [ ] 2.19 Run full test suite. Fix any breakage.
  - Command: `pytest tests/ -x -q`
  - Commit: `phase(2.19): Phase 2 complete — routes decomposition verified`

---

## Phase 3 — Apply Comment Standard (Engine Core)

**Goal**: All engine files not yet touched in Phase 1-2 get compliant docstrings.
**Model**: Cheapest available throughout.
**Files**: `vessel_engine/auth.py`, `vessel_engine/renderer.py`, `vessel_engine/context.py`,
           `app.py`, `database.py`, `db_init.py`, `shared_backend/` modules.

- [ ] 3.1 Apply comment standard to `vessel_engine/auth.py`. Commit.
- [ ] 3.2 Apply comment standard to `vessel_engine/renderer.py`. Commit.
- [ ] 3.3 Apply comment standard to `vessel_engine/context.py`. Commit.
- [ ] 3.4 Apply comment standard to `database.py` and `db_init.py`. Commit.
- [ ] 3.5 Apply comment standard to `shared_backend/auth/crypto.py` and `permissions.py`. Commit.
- [ ] 3.6 Apply comment standard to `shared_backend/services/`. Commit.
- [ ] 3.7 Apply comment standard to `kotodama_admin/routes.py`. Commit.
- [ ] 3.8 Run test suite. Commit: `phase(3.8): Phase 3 complete — comment standard applied engine-wide`

---

## Phase 4 — Dead Code Cleanup

**Goal**: Remove orphan files, consolidate redundant code.
**Model**: Cheapest for search/audit, mid for any logic consolidation.

- [ ] 4.1 Audit and delete `vessel_engine/skiils.py` (orphan, typo'd, non-functional).
  - Verify it is not imported anywhere: `grep -rn "skiils" --include="*.py" .`
  - Commit: `phase(4.1): delete orphan vessel_engine/skiils.py`

- [ ] 4.2 Audit `initialize_tables.py` vs `db_init.py` — consolidate or delete.
  - Read both files. Check if `initialize_tables.py` is called anywhere.
  - Decision: if fully superseded, delete it. If still called, fold its logic into `db_init.py`.
  - Commit: `phase(4.2): consolidate/remove initialize_tables.py`

- [ ] 4.3 Remove `db.sqlite` (0-byte file) from repo.
  - Command: `git rm db.sqlite`
  - Verify it is in `.gitignore` so it doesn't reappear.
  - Commit: `phase(4.3): remove empty db.sqlite, ensure gitignore covers it`

- [ ] 4.4 Audit `backup_cron.py` vs `vessel_backup_restore.py` for overlap. Remove or consolidate.
  - Commit: `phase(4.4): resolve backup module overlap`

- [ ] 4.5 Run test suite. Commit: `phase(4.5): Phase 4 complete — dead code removed`

---

## Phase 5 — Module System Foundation

**Goal**: Build `vessel_engine/modules/` with registry, contract, and `@require_feature` decorator.
**Model**: Mid-tier for registry architecture, cheapest for individual module scaffolding.

- [ ] 5.1 Create `vessel_engine/modules/` directory.
  - Files: `__init__.py`, `_registry.py`
  - `_registry.py`: `MODULES` dict, `feature_enabled(tenant, feature)`, `@require_feature(feature)` decorator
  - Verification: `python -c "from vessel_engine.modules._registry import require_feature; print('ok')"`
  - Commit: `phase(5.1): create vessel_engine/modules/ with registry and require_feature`

- [ ] 5.2 Create module scaffold script `scripts/scaffold_module.py`.
  - Creates the directory structure for a new module from a template:
    `__init__.py`, `db.py`, `routes.py`, `tests/test_db.py`, `tests/test_routes.py`, `MODULE.md`
  - Usage: `python scripts/scaffold_module.py <module_id>`
  - Verification: `python scripts/scaffold_module.py test_module && ls vessel_engine/modules/test_module/`
  - Commit: `phase(5.2): create scaffold_module.py script`

- [ ] 5.3 Create `scripts/enable_module.py`.
  - Reads module's `DEFAULT_CONFIG`, writes keys to vessel Runes, runs `db.run_migrations(tenant)`,
    runs `babel_sync.sh <slug> all`
  - Usage: `python scripts/enable_module.py <vessel_slug> <module_id>`
  - Verification: dry-run against bigyes for messaging module (not yet existing — verify script logic only)
  - Commit: `phase(5.3): create enable_module.py script`

- [ ] 5.4 Migrate existing BigYes features into modules — scaffold only (no logic yet):
  Create empty module directories for: `messaging`, `payments`, `scheduling`,
  `attendance`, `belt_system`, `challenges`, `trophies`, `shows`, `shifts`
  - Command: run `scaffold_module.py` for each
  - Commit: `phase(5.4): scaffold all known modules`

- [ ] 5.5 Migrate `challenges` logic from `db/bigyes/challenges.py` + `routes/bigyes.py` into
  `vessel_engine/modules/challenges/` (db.py + routes.py).
  - This is the first real module migration — use it to prove the pattern.
  - The source functions are already isolated in Phase 1-2, so this is a copy + register.
  - Add `@require_feature('challenges')` to all challenge routes.
  - Verification: feature works with `features.challenges = true` in bigyes Runes
  - Commit: `phase(5.5): migrate challenges into vessel_engine/modules/challenges/`

- [ ] 5.6 Migrate `trophies` into `vessel_engine/modules/trophies/`. Same pattern as 5.5.
  - Commit: `phase(5.6): migrate trophies into vessel_engine/modules/trophies/`

- [ ] 5.7 Migrate `shifts` (volunteer shifts) into `vessel_engine/modules/shifts/`.
  - Commit: `phase(5.7): migrate shifts into vessel_engine/modules/shifts/`

- [ ] 5.8 Write `MODULE.md` for challenges, trophies, shifts. Model: cheapest.
  - Commit: `phase(5.8): write MODULE.md for challenges, trophies, shifts`

- [ ] 5.9 Write tests for challenges module (if not already present). Model: cheapest.
  - Commit: `phase(5.9): add tests for challenges module`

- [ ] 5.10 Run test suite. Commit: `phase(5.10): Phase 5 complete — module system operational`

---

## Phase 6 — Per-Vessel CSS Architecture

**Goal**: Every vessel gets `tokens.css`, `components.css`, `layout.css`, `nd-mode.css`,
`overrides.css`, and a `tailwind.config.js` referencing the CSS vars.
**Do one vessel at a time. Start with BigYes (live, most developed).**
**Model**: Mid-tier for architecture decisions, cheapest for CSS passes.

> **2026-07-21 note — read before resuming 6.3a–6.3e.** `admin.html`, `classes.html`, and
> `profile.html` gained new markup today (student-profile classmates slide-in panel,
> whole-card-clickable class cards, teacher/classmate messaging buttons) — released to
> production the same day. Any future hex/inline-style pass on these three files must
> preserve, not flatten:
> - The `.by-panel` / `.by-panel-inner` slide-in panel block added to `profile.html`,
>   which deliberately matches `classes.html`'s pre-existing pattern — don't re-center it
>   or invent a different modal style.
> - The `data-*` attribute + `.dataset` pattern used on the class card, teacher-message
>   button, and classmate-row buttons — this replaced `{{ ... | tojson }}` embedded
>   directly in `onclick="..."`, which breaks because `tojson`'s literal double-quotes
>   truncate the HTML attribute. This bit three separate buttons before tonight's fix;
>   do not reintroduce inline `tojson` in an `onclick`/`onclick`-like attribute anywhere.
> - The `{{ _('...') }}` / JS-constant i18n wrapping already applied to the new strings.
> - The hardcoded `['#FBBF24','#F472B6']` avatar-tint fallback in `profile.html`'s
>   classmate-row JS — a legitimate hex exception (dynamic per-user tint color, not a
>   design token), same category as other avatar-gradient exceptions already accepted
>   elsewhere in this phase. Don't "fix" it into a CSS var.
> Where today's changes and an older phase-6 assumption disagree, today's changes win.

- [ ] 6.1 Read `instances/bigyes/BigYes Design Language.html` fully. Extract all token values.
  - Create `instances/bigyes/static/css/tokens.css` from the existing `:root {}` block.
  - Every CSS custom property from the design language file goes here.
  - No other rules — tokens only.
  - Commit: `phase(6.1): extract BigYes design tokens into tokens.css`

- [ ] 6.2 Create `instances/bigyes/tailwind.config.js`.
  - Map Tailwind theme keys to the CSS vars defined in tokens.css.
  - Colors, fontFamily, borderRadius, spacing scale.
  - Verification: build Tailwind and confirm `bg-yes` resolves.
  - Commit: `phase(6.2): create BigYes tailwind.config.js referencing CSS vars`

- [x] 6.3a Replace hardcoded hex colors in high-impact files — done 2026-07-21.
  - Files: admin.html (41 hex, re-verified count), classes.html (14 hex), ensemble_room.html (11 hex)
  - **Bigger finding than the microstep expected**: all three files are standalone pages
    (`<!doctype html>` of their own, not `{% extends "base.html" %}`) that never linked the
    `tokens.css`/`components.css`/`layout.css`/`nd-mode.css`/`overrides.css` chain at all.
    Each had instead redeclared a *partial, stale* copy of the `:root` token block inline with
    raw hex — missing `--by-success-green`, `--by-warning-*`, and every other business-logic
    token the file's own rules already referenced via `var()` (e.g. admin.html's
    `.chip-active`/`.chip-waiting`), meaning those `var()` calls were silently resolving to
    nothing before this fix. Added the 5-file CSS `<link>` chain to all three (matching
    base.html's order) and deleted each duplicate `:root` block — tokens.css is now the single
    source of truth for all three, not just base.html-extending templates.
  - Mapped every remaining raw hex to an existing `--by-*` token where one matched. Added new
    tokens to tokens.css where no equivalent existed: `--by-on-accent` (white text on
    saturated/dark surfaces — matches the un-tokenized `#fff` already used in
    `BigYes Design Language.html`'s own `.btn.danger`/`.tag.tomato`), `--by-tier-discount`,
    `--by-success-dark-bg`/`-text`, `--by-error-dark-bg`/`-text`/`-border`, and four
    Ensemble-Room activity-category pairs (`--by-cat-status/scene/character/group-bg`/`-border`).
  - Left untouched, as documented exceptions: dynamic per-user avatar-tint gradient arrays
    (same category as profile.html's already-accepted exception) and one false-positive grep
    match (`$('#addPerformerBtn')` — a jQuery ID selector, not a color).
  - **CORRECTION, same day, after first push**: the `<link>` chain added above turned out to
    404/503 in every environment tested — confirmed via live network inspection on
    `bigyes.lvh.me:5004/dashboard` (admin.html) AND `/profile` (a base.html page never touched
    today). Root cause: `Flask(__name__, template_folder='templates')` in `app.py` never sets
    `static_folder`, so Flask's default `static` endpoint serves from the repo-root `/static/`
    directory (which holds only `kotodama.css`, the engine/Scrying-Pool stylesheet) — there is
    no route anywhere in the codebase serving `instances/<vessel>/static/*`. This means
    `{{ url_for('static', filename='css/tokens.css') }}` has **never** worked for vessel CSS,
    including in base.html since Phase 6.7/6.9 — it was masked there too, almost certainly by
    base.html's own remaining inline styles, though that wasn't independently confirmed today.
    **Reverted**: restored a local `:root` block (with raw hex, necessarily — that's the actual
    definition site) in all three files so they render correctly regardless of the broken link
    chain, this time complete (includes every token these files' `var()` calls need, old and
    new). Kept the `<link>` tags in as inert scaffolding for whenever the real fix lands.
    **New follow-up item, not yet numbered in this plan**: add a real Flask route serving
    `instances/<slug>/static/<path:filename>` (likely in `vessel_engine/routes/__init__.py`,
    gated on `g.tenant`) so the CSS chain can actually take over from local inline blocks
    vessel-wide. This is a separate, higher-risk change (touches core routing for every vessel
    and every page) and needs its own microstep + testing, not a quick patch inside 6.3a.
  - **Also fixed during the revert**: classes.html had mapped `#FFF5F3` (pale tomato-tinted
    alert background) to the existing `--by-warning-bg` token (`#FFFBEB`, a different, yellow
    color) — a real color mismatch from the first pass, unrelated to the link-chain bug. Added
    a correct `--by-alert-bg: #FFF5F3` token instead and fixed the reference.
  - First push (`af5c8c8` bigyes / `656c3e5` parent) already landed on staging with the broken
    link-chain version. This revert is a follow-up commit — not yet pushed, see SESSION_STATE.md
    for the exact commands.

- [ ] 6.3b Replace inline `style=` attributes in admin.html.
  - File: admin.html (583 style= occurrences)
  - Strategy: Convert inline styles to Tailwind utility classes where possible; move complex styles to overrides.css
  - Expected outcome: ~250–300 lines of changes
  - Commit: `phase(6.3b): replace inline styles in admin.html with Tailwind utilities`

- [ ] 6.3c Replace inline `style=` attributes in classes.html.
  - File: classes.html (330 style= occurrences)
  - Strategy: Same as 6.3b
  - Commit: `phase(6.3c): replace inline styles in classes.html with Tailwind utilities`

- [ ] 6.3d Replace inline `style=` attributes in ensemble_room.html.
  - File: ensemble_room.html (237 style= occurrences)
  - Strategy: Same as 6.3b
  - Commit: `phase(6.3d): replace inline styles in ensemble_room.html with Tailwind utilities`

- [ ] 6.3e Replace styles in remaining files (reports.html, finances.html, partials).
  - Files: reports.html, finances.html, activity_log.html, callboard.html, profile.html, comms.html, login.html, etc.
  - Strategy: Systematic replacement of hex colors and inline styles
  - Commit: `phase(6.3e): replace hardcoded styles in remaining BigYes templates`

- [ ] 6.4 Create `instances/bigyes/static/css/overrides.css`.
  - Populate with any known style patches currently scattered in templates or inline.
  - Every rule must have a `/* WHY: ... */` comment.
  - Commit: `phase(6.4): create BigYes overrides.css with documented patches`

- [ ] 6.5 Repeat 6.1–6.4 for `dojodesk`. Create `DOJODESK_DESIGN.md` first if it doesn't exist.
  - Commit per sub-step: `phase(6.5.x): [dojodesk equivalent]`

- [ ] 6.6 Repeat 6.1–6.4 for `rayfitness`. Create `RAYFITNESS_DESIGN.md` first if needed.
  - Commit per sub-step: `phase(6.6.x): [rayfitness equivalent]`

- [x] 6.7 (BigYes only) CSS chain links added to `instances/bigyes/templates/base.html`.
  Commit: `89f5f2e fix(6.7): add CSS chain links to BigYes base.html`. Still pending for
  `templates_forge/` shared bases and for dojodesk/rayfitness once those vessels are
  unblocked — not in scope while dojodesk awaits reimport and rayfitness awaits its
  gym-template redo.

- [x] 6.8a Run test suite. Verified 2026-07-16: `python -m pytest tests/ -q` → 50 passed, matches
  pre-Phase-1 baseline exactly. No regressions from any Phase 6 work.
  Commit: `phase(6.8a): test suite verified, no regressions`

- [ ] 6.8b Visual inspection of each vessel — deferred 2026-07-16, not yet done. Do not mark Phase 6
  complete until this runs and the known gaps below are resolved or explicitly accepted:
  - ~~BigYes: `components.css` and `layout.css` are committed but empty (0 bytes).~~
    Superseded by 6.9 (2026-07-16) — both files now hold the real, relocated CSS.
  - BigYes: raw hex values remain in admin.html, comms.html, profile.html, classes.html,
    ensemble_room.html, reports.html, login.html (some legitimate — avatar tint gradients — some not).
  - RayFitness: `base.html` never wired to tokens.css/tailwind.config.js at all — still on Tailwind
    CDN + inline JS config with an unrelated dark theme. Low priority: user confirmed rayfitness is
    demo-only and will be deleted/reused as a template — do not invest design effort without asking.
  - DojoDesk: blocked entirely, needs external reimport (see SESSION_STATE.md). Skip until reimport.

- [x] 6.9 Populate BigYes `components.css` and `layout.css` — done 2026-07-16 via relocation,
  not fresh authoring. Discovered `base.html` had a ~190-line inline `<style>` block that was the
  *actual* live source of every `--by-*` token/class used across all 1966 `style=` occurrences in
  bigyes templates — `tokens.css` (unprefixed names) was dead weight. Moved the inline block's
  content into tokens.css (--by-* tokens), components.css (.by-* classes, select/checkbox resets),
  and layout.css (body reset, nav dropdown transitions), verbatim/same-behavior except the inline
  scrollbar rule was dropped in favor of overrides.css's pre-existing one. User visually verified
  on localhost:5004 — no regressions. Commit: `phase(6.9): relocate base.html inline styles into tokens/components/layout.css`

- [x] 6.9b Consolidate legacy unprefixed tokens to `--by-*` — done 2026-07-16. tokens.css rewritten
  to a single --by-* namespace (added --by- prefixed business-logic colors that had no prefixed
  equivalent yet); a one-time script (`_migrate_tokens.py`, deleted after use) renamed all 323
  remaining `var(--x)` references across 14 templates + overrides.css. Verified via pytest
  (50 passed) and visual check on localhost:5004 — no regressions. Commit `ececef1` (bigyes),
  `4248655` (parent pointer).

- [x] 6.9c Volunteer shifts feature bug — root-caused and fixed 2026-07-21. Both page views
  (`/volunteer-shifts` student page, `/backstage/volunteer-shifts` stage-manager roster page)
  existed only in dead `vessel_engine/routes_old.py`; they were never migrated when shift
  routes were decomposed (Phase 2) and later moved to the module system (Phase 5) — only the
  5 `/api/shift/*` endpoints made that move, so both nav links 404'd. Ported both routes
  verbatim into `vessel_engine/modules/shifts/routes.py`, alongside the API endpoints they
  belong with. Verified live on localhost:5004, released to production same day.
  Commits: `f93b6f6` (engine fix), `a8da370` (bigyes submodule pointer advance).

---

## Phase 6.5 — Familiars: Independent Webapp Hosting

**PRIORITIZED 2026-07-23 — starts now, ahead of the remaining Phase 6 CSS backlog (6.3a–6.3e,
6.8b).** Next actionable microstep is 6.5.0.

**Naming, folder location, git, display-name format, name/avatar generation, and reshuffle scope
all decided 2026-07-23 (see below) — no longer open questions. Expanded same day with the
naming/avatar/menu requirements below; microstep numbers changed from the first draft since two
new microsteps (6.5.2, 6.5.3) and one (6.5.7) were inserted — nothing in this phase had started,
so renumbering is safe.**

**Goal**: Add a second deployment path alongside vessel-template deployment. A **Familiar** is a
small, self-contained webapp (game, quirky toy, light productivity tool) hosted by Kotodama at
its own URL, built from uploaded HTML/CSS/JS, with its own generated name and avatar. Unlike a
Vessel, a Familiar has no CMS scaffolding, no tenant database, no module system, and no
dependency on `vessel_engine/` at runtime beyond a thin static-serving route. Persistence, if
any, is client-side only (localStorage/IndexedDB) — never a server-side DB table.
**Why numbered 6.5, not 7**: requested 2026-07-23, inserted between the CSS work and ND mode —
but it is not CSS work, so it isn't folded into 6.3a–6.3e or 6.8b, and a decimal phase number
avoids renumbering Phases 7–12 (several of which are already cross-referenced by number elsewhere,
e.g. SESSION_STATE.md's "Phase 7 deferred until 6.3e" note). **Sequencing note**: this phase is
now being worked *before* 6.3a–6.3e/6.8b complete — those remain open, just not blocking.
**Risk**: High — new deployment concept, new routing surface, a new isolation guarantee to get
right (a Familiar failing or vanishing must never propagate into engine or Vessel code paths), a
new external dependency (AI image generation on the request path of Familiar creation — network
call, latency, cost, possible failure, must degrade gracefully), *and* a hard security
requirement: Familiars host arbitrary uploaded/AI-authored HTML/CSS/JS and must be unable, under
any circumstance, to read Kotodama's or a Vessel's session/cookies, call their APIs, or otherwise
be used as an attack surface against the engine. Treat the security work in this phase as
load-bearing, not a follow-up polish pass.
**Model**: Mid-tier for the design doc, registry, routing/isolation work, the avatar-generation
integration, and all security work (origin isolation, CSP, upload hygiene). Cheapest for the name
generator, Scrying Pool copy/UI text, and the per-Familiar doc template.

### Design decisions (locked 2026-07-23)
- **Name**: **Familiar** (not "Independent Spirit") — use this term everywhere: code, UI copy,
  docs, commit messages, table/column names.
- **Folder location**: new top-level `familiars/<slug>/` tree, sibling to `instances/`. Nothing
  that globs `instances/*/` for Vessel submodules will ever encounter a Familiar.
- **Git**: each Familiar is its own plain git repo — **not** a Kotodama submodule. It has no
  relationship to Kotodama's or any vessel's git history/headers. None of GIT_WORKFLOW.md's
  submodule push-order rules, staging/main discipline, or pre-push hook apply to a Familiar's
  own repo. (Kotodama's own repo still only ever commits the `familiars/` folder's *existence*
  and registry row on `staging`, same as any other engine change — the Familiar's internal repo
  is entirely separate and user-managed.)
- **Display name format**: `"{Familiar Name} - {Project Name}"`, e.g. `"Abraxas - Tarot
  Reading"`. Project Name is always typed by the user at creation — it's what the app actually
  is/does. Familiar Name defaults to a procedurally generated word, but can be typed/overridden
  by the user at creation or any time after.
- **Familiar name generation**: a procedural generator (syllable/fragment combination in an
  occult register — not a fixed curated list), with a manual text-entry override always
  available alongside the generated suggestion, both at creation and later.
- **Avatar**: AI-generated per Familiar — a creature/animal image, not literal demon/occult
  art — produced via a fixed style-guide prompt template so every Familiar's avatar matches
  Kotodama's visual identity and stays consistent with every other Familiar's avatar. Explicitly
  avoid cartoony or kawaii aesthetics. Exact image-generation provider/API and the prompt
  template itself are open decisions for 6.5.0 to resolve and record in writing.
- **Reshuffle scope**: available anytime, not just at creation — a per-Familiar edit view lets
  you reroll the procedural name (or type your own) and/or regenerate the avatar (same
  style-guide prompt template) independently.
- **Navigation**: Familiars get their own top-level section in the Scrying Pool sidebar, not
  nested under Vessels, with their own dedicated "New Familiar" deployment flow — fully separate
  from the Vessel conjure dialog.

### Security decisions (locked 2026-07-23)

**Non-negotiable framing**: a Familiar hosts uploaded and/or Claude-authored HTML/CSS/JS that
Kotodama did not write and cannot fully trust. Every decision below exists to guarantee that
nothing a Familiar's code does — however malicious or merely buggy — can read a Kotodama or
Vessel session, call a Kotodama or Vessel API/route, or otherwise reach outside its own folder
and origin.

- **Origin isolation — REVISED 2026-07-23 (see FAMILIARS.md §1.1 for the full correction)**: each
  Familiar is served on its own subdomain, using the **same flat pattern as Vessels** —
  `<slug>.kotodamaapp.com`, a sibling of `bigyes.kotodamaapp.com`, not a dedicated sub-namespace.
  The original draft of this decision proposed a `familiars.` sub-namespace specifically to guard
  against a future broadly-scoped session cookie (`Domain=.kotodamaapp.com`) — that reasoning was
  wrong and is corrected in FAMILIARS.md rather than silently dropped: cookie-domain matching is a
  suffix match over labels, so a broadly-scoped cookie would reach a `familiars.` sub-namespace
  just as easily as a flat sibling subdomain. There was no real security gain from the extra
  label, and the project owner doesn't have (and doesn't want to add) a second-level DNS wildcard
  in Render. The actual isolation guarantee comes from 6.5.0's verified finding that Kotodama's
  session cookie is host-only today (not from subdomain depth), protected going forward by the
  regression test in 6.5.13. **New consequence**: Vessels and Familiars now share one flat
  subdomain namespace, so a slug must be validated as unique across *both* `vessels.vessel_slug`
  and `familiars.slug` — added as a requirement to 6.5.1 and 6.5.4.
- **Content-Security-Policy**: permissive on `script-src`/`style-src` (`'self' 'unsafe-inline'`)
  so simple single-file uploaded/AI-authored apps work as-is without splitting inline JS into
  separate files. `connect-src 'self'` — deliberately *not* an explicit blocklist of Kotodama/
  Vessel domains, because same-origin-only `connect-src` combined with subdomain isolation above
  already makes any fetch/XHR/WebSocket back into Kotodama or a Vessel impossible by construction
  (different origin, no CORS grant, nothing to allow). Also set baseline security headers
  regardless of CSP: `X-Content-Type-Options: nosniff`, and `frame-ancestors` restricted to
  prevent a Familiar being iframed into a page designed to phish it (or vice versa).
- **Resource limits**: explicitly deferred — no file-size, total-storage, or upload-rate caps in
  this phase. This is a deliberate scope cut for a personal-hosting context, not an oversight;
  revisit only if it becomes a real problem.
- **Content vetting**: passive isolation only — uploaded code content is not scanned for
  suspicious patterns; the origin/CSP sandbox above is considered sufficient. This is distinct
  from, and does not replace, ordinary upload hygiene (file-extension allowlist, path-traversal
  protection — see 6.5.6): those are baseline safe-upload practice, not "active scanning," and
  apply regardless of this decision.
- **Server-side execution**: never, under any circumstance, does anything under `familiars/`
  execute server-side — Flask serves bytes, full stop. No extension, no configuration, no
  future convenience feature may introduce server-side execution of uploaded Familiar content.
  This is the one rule in this section with zero exceptions.

### Design first
- [x] 6.5.0 Write `FAMILIARS.md` at repo root — **done 2026-07-23**. Codifies all locked
  decisions, plus resolves and records in writing:
  - The isolation contract (FAMILIARS.md §5): Kotodama holds no foreign key, no required
    reference, and no exception path that depends on a Familiar's folder existing. A missing
    folder degrades to a dashboard warning, never a 500.
  - `.gitignore` updated with a `familiars/*/` entry (mirrors the existing `instances/*/` pattern)
    in the same pass, so Kotodama's own repo never tracks a Familiar's contents/nested `.git/`.
  - **Security verified against the actual running code, not assumed**: read `app.py` in full and
    grepped the whole repo for `SESSION_COOKIE` — zero matches anywhere. Flask's default with no
    `SESSION_COOKIE_DOMAIN` set is a host-only cookie, so Kotodama's session cookie is not shared
    across subdomains today, independent of anything built in this phase. This finding is what
    the isolation guarantee actually rests on (see the revised Origin isolation bullet above) —
    protected going forward by a regression test added in 6.5.13, not by subdomain structure.
  - Exact CSP header value for 6.5.5, and the upload file-extension allowlist for 6.5.6 (both
    recorded in FAMILIARS.md §1.4–1.5, flagged PROPOSED where not yet reviewed against real use).
  - Registry schema drafted (FAMILIARS.md §3, finalized in 6.5.1); name-generator fragment-file
    *format* fixed (FAMILIARS.md §4.1, actual word lists deferred to 6.5.2).
  - Image-generation vendor: researched free options 2026-07-23 (FAMILIARS.md §4.2) —
    Pollinations.ai (free, keyless, single HTTP GET) recommended as primary, Hugging Face's free
    Serverless Inference API as documented fallback. Final pick still pending confirmation before
    6.5.3 is implemented — do not treat as locked yet.
  - **Subdomain scheme corrected same day, after this doc's first draft** — see the revised Origin
    isolation bullet above and FAMILIARS.md §1.1 for the full correction (the original `familiars.`
    sub-namespace didn't add the protection it claimed to; dropped in favor of the flat scheme
    Vessels already use).
  - Commit: `docs(6.5.0): write FAMILIARS.md — spec for independent webapp hosting`

### Registry
- [x] 6.5.1 Add a `familiars` table to the Scrying Pool's own DB (not any vessel DB, not the
  table that backs Vessels). **Done 2026-07-23.**
  - Columns: `slug`, `familiar_name`, `project_name`, `url_path`, `folder_path`,
    `avatar_asset_path`, `avatar_generation_prompt` (stored for regeneration/debugging),
    `created_at`, `health_status` (`ok` | `missing_folder`), `last_health_check`.
    `display_name` is computed (`"{familiar_name} - {project_name}"`), not stored redundantly.
  - Deliberately a separate table from whatever backs Vessels — a Familiar is not a Vessel and
    must never accidentally satisfy code written to expect one (Arcana Tier, Runes, module
    system, etc. do not apply).
  - **New requirement (2026-07-23, since the subdomain scheme change)**: Vessels and Familiars now
    share one flat subdomain namespace (`<slug>.kotodamaapp.com` for both) — a slug must be
    validated as unique across *both* `vessels.vessel_slug` and this new `familiars.slug` before
    either can be created. Add/confirm the cross-table check here; 6.5.4's creation flow calls it.
  - Files to read: wherever the Vessel/tenant registry currently lives (`database.py` or
    `db_init.py` — confirm exact location before writing the migration)
  - **Implemented**: `familiars` table added to `PLATFORM_SCHEMA` in `db_init.py` (fresh installs)
    plus a new idempotent `migrate_familiars_table()` (existing installs), wired into
    `create_app()` in `app.py` alongside the other two startup migrations. Schema matches
    FAMILIARS.md §3 with one refinement: `url_path` renamed to `subdomain` (TEXT UNIQUE NOT NULL)
    to mirror the `vessels` table's own naming convention. Cross-table slug-uniqueness check
    implemented as `is_slug_available(slug)` in a new
    `shared_backend/services/familiar_service.py` (mirrors `tenant_service.py`'s shape without
    sharing code with it, per AI_LAWS Law 10) — checks both `vessels.vessel_slug` and
    `familiars.slug` since SQLite can't express a uniqueness constraint spanning two tables.
  - Verification (run these yourself — no sandbox execution for this project):
    ```bash
    python -c "from db_init import migrate_familiars_table; print('ok')"
    python -c "from shared_backend.services.familiar_service import is_slug_available; print('ok')"
    python -c "from app import create_app; app = create_app(); print('ok')"
    ```
    Then confirm the table exists: `sqlite3 kotodama.db ".schema familiars"`
  - Commit: `phase(6.5.1): add familiars registry table to Scrying Pool DB`

### Name & avatar generation
- [ ] 6.5.2 Build the procedural Familiar-name generator.
  - A small, pure function reading word-fragments from the data file decided in 6.5.0, combining
    them into occult-register names (e.g. "Abraxas"). No fragment list hardcoded in logic.
  - Exposes a "generate one" call used by both the creation flow (6.5.4) and the edit view
    (6.5.7); manual override (typing a name directly) is handled by the caller, not this module.
  - Files to create: `vessel_engine/familiars/naming.py` + a fragments data file
  - Verification: generate 20 sample names, eyeball for tone, length, and duplicate risk
  - Commit: `phase(6.5.2): add procedural Familiar-name generator`

- [ ] 6.5.3 Integrate AI avatar generation for Familiars.
  - Call the image-generation provider chosen in 6.5.0 with the exact style-guide prompt
    template from 6.5.0. Store the resulting image under the Familiar's own asset path (path
    convention decided in 6.5.0) plus a reference in the registry (`avatar_asset_path`,
    `avatar_generation_prompt`).
  - Must degrade gracefully: a failed/timed-out generation call cannot block Familiar creation —
    fall back to a neutral placeholder image, allow regeneration later via 6.5.7.
  - Verification: generate avatars for 5 test Familiars; visually confirm consistent style/tone
    (not cartoony/kawaii) across all 5; verify the placeholder fallback path by forcing a
    simulated provider failure
  - Commit: `phase(6.5.3): integrate AI avatar generation for Familiars`

### Deployment flow
- [ ] 6.5.4 Add a dedicated "Familiars" section to the Scrying Pool sidebar with its own
  "New Familiar" deployment flow — fully separate from the Vessel conjure dialog, not an option
  inside it.
  - Flow: user types Project Name (required) → 6.5.2 suggests a Familiar Name (editable/
    rerollable) → 6.5.3 generates an avatar automatically (rerollable before confirming) →
    confirm creates `familiars/<slug>/` with a placeholder `index.html`, writes the registry row.
  - **Slug validation (2026-07-23)**: since Familiars and Vessels now share one flat subdomain
    namespace (see revised Origin isolation decision above), reject a candidate slug that already
    exists in *either* `vessels.vessel_slug` or `familiars.slug` — call the cross-table check
    added in 6.5.1, don't duplicate the logic here.
  - UI copy explains the Vessel-vs-Familiar distinction plainly.
  - Files to read/create: `kotodama_admin/routes.py` (new Familiars section + routes), new
    Scrying Pool templates for the sidebar section and the deploy dialog
  - Verification: manual — create a test Familiar end-to-end; confirm name, avatar, URL, folder,
    and registry row all exist and match; attempt to create a Familiar reusing an existing
    Vessel's slug and confirm it's rejected
  - Commit: `phase(6.5.4): add dedicated Familiars section and deployment flow to Scrying Pool`

- [ ] 6.5.5 Add a minimal Flask blueprint serving `familiars/<slug>/` static content on its own
  subdomain — fully separate from `vessel_bp`, no auth/session/module-system overhead, and
  carrying the full security decisions locked above:
  - Resolve the Familiar by subdomain. **Scheme corrected 2026-07-23**: Familiars use the same
    flat `<slug>.kotodamaapp.com` pattern as Vessels, not a dedicated sub-namespace — see the
    revised Origin isolation decision above and FAMILIARS.md §1.1/§1.3. Concretely: after
    `resolve_tenant()` in `app.py` finds no matching Vessel, look up the same first-label slug
    against the `familiars` table (FAMILIARS.md §1.3 has illustrative code) — do not modify
    `resolve_tenant()` itself to know about Familiars, keep the two lookups separate. Serves
    `index.html` at the root, all other uploaded files as static assets.
  - Set `Content-Security-Policy` with the exact value recorded in 6.5.0
    (`script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'`,
    plus `frame-ancestors` restricted), and `X-Content-Type-Options: nosniff` on every response
    from this blueprint.
  - Confirm Kotodama's own session cookie is genuinely invisible from a Familiar's origin — this
    is the isolation guarantee, not just the CSP header; verify both.
  - Files to create: `vessel_engine/familiars_bp.py`
  - Verification: request a deployed Familiar's subdomain, confirm it serves the uploaded
    `index.html`; from a test Familiar's own JS, attempt `document.cookie` and a `fetch()` to a
    Kotodama admin route — confirm the cookie is absent and the fetch is blocked/fails
  - Commit: `phase(6.5.5): add standalone subdomain-routed blueprint for Familiar hosting, with CSP and cookie isolation`

- [ ] 6.5.6 Add an admin-only upload endpoint so KamiSama can push HTML/CSS/JS into a Familiar's
  folder after creation, from the Scrying Pool.
  - Baseline upload hygiene (per Security decisions above — this is ordinary safe-upload
    practice, not the "active scanning" that was explicitly declined): enforce the file-extension
    allowlist recorded in 6.5.0 (html/css/js/json/common image and font types — no server-
    executable extension is ever accepted, regardless of allowlist config); sanitize filenames
    and reject path traversal (`../`, absolute paths, symlinks) by resolving the final write path
    and confirming it stays inside that Familiar's own `familiars/<slug>/` folder before writing.
  - Files to read: the existing bulk-upload pattern in `roster.py` for accepted-file-type /
    validation conventions — reuse it, don't reinvent
  - Verification: upload a test file, confirm it lands in `familiars/<slug>/` and serves; attempt
    an upload with a `../` path and a disallowed extension (e.g. `.php`), confirm both are
    rejected
  - Commit: `phase(6.5.6): add Familiar file upload endpoint with extension allowlist and path-traversal protection`

### Edit & reshuffle
- [ ] 6.5.7 Add a per-Familiar edit view in the Scrying Pool Familiars section: reroll or
  manually type a new Familiar Name, regenerate the avatar (same style-guide template from
  6.5.3), edit Project Name.
  - Reuses the name generator (6.5.2) and avatar integration (6.5.3) built for creation — no
    duplicated generation logic.
  - Verification: reshuffle name and avatar independently on a test Familiar; confirm the
    registry updates and the computed `display_name` reflects the change immediately
  - Commit: `phase(6.5.7): add Familiar edit view — reshuffle name/avatar anytime`

### Safekeeping pass
- [ ] 6.5.8 Audit `vessel_engine/` and `kotodama_admin/` for small, already-self-contained
  utility functions or mini-tools that could serve as reference Familiars. Copy (never move)
  them into a new `familiar_templates/` reference folder — explicitly **not** wired into the
  Vessel template deployment pipeline, kept only as example starting points for future Familiars.
  - Files to read: none speculatively — grep for candidates first, list them before copying
  - Verification: `familiar_templates/` contains only copies; originals untouched; nothing in
    `scripts/scaffold_module.py` or the Vessel deploy flow references this folder
  - Commit: `phase(6.5.8): copy candidate engine utilities into familiar_templates/ for safekeeping`

### Claude awareness
- [ ] 6.5.9 Update the `kotodama` skill's session-start protocol with an explicit carve-out: if
  the AI is working inside `familiars/<slug>/`, the Kotodama Session Start Protocol (AI_LAWS.md
  Section 1) does **not** apply — no `CLAUDE.md` / `AI_LAWS.md` / `MASTER_PLAN.md` /
  `SESSION_STATE.md` read, no git submodule rules, no design-authority lookup. Read only that
  Familiar's own local doc (from 6.5.12) and work directly on its files.
  - Files to read: the kotodama skill file itself
  - Verification: re-read the updated skill file; confirm the carve-out is defined by folder
    path, not by inference — an incoming AI should be able to tell instantly which protocol
    applies
  - Commit: `docs(6.5.9): add Familiar carve-out to kotodama skill session-start protocol`

### Security verification
- [ ] 6.5.10 Run a manual pentest-style pass against a real deployed test Familiar before this
  phase is considered safe to use for anything real. Do not skip or shortcut this — it is the
  step that actually proves the Security decisions above hold, not just that the code implementing
  them exists.
  - From the Familiar's own JS console: attempt to read `document.cookie` for Kotodama's/a
    Vessel's session — confirm nothing sensitive is visible.
  - From the Familiar's own JS: attempt `fetch()`/`XMLHttpRequest` against a known Kotodama admin
    route and a known Vessel API route — confirm both fail (blocked by CSP `connect-src 'self'`
    and/or CORS, verify which and record it).
  - Attempt an upload with a path-traversal filename (`../../app.py`) and a disallowed extension
    (`.php`, `.py`) — confirm both are rejected by 6.5.6, not merely by client-side validation.
  - Attempt to load the Familiar's URL inside an `<iframe>` on a throwaway test page, and attempt
    to load a Kotodama admin page inside an iframe on the Familiar — confirm `frame-ancestors`
    blocks both directions.
  - Confirm deleting the Familiar's folder mid-session doesn't leak a stack trace or 500 to its
    visitors, or affect any other Familiar/Vessel/the engine.
  - **New check (2026-07-23, since Familiars and Vessels now share one flat subdomain
    namespace)**: attempt to create a Familiar reusing an existing Vessel's slug (and vice versa
    if there's a matching path on the Vessel-provisioning side) — confirm the cross-table
    uniqueness check from 6.5.1 rejects it, so a host can never resolve ambiguously.
  - Record results (pass/fail per check, and what would need fixing for any fail) directly in
    this microstep's commit message or in `FAMILIARS.md` — this is the artifact that proves the
    isolation guarantee, keep it.
  - Commit: `phase(6.5.10): security verification pass — origin isolation, CSP, upload hygiene, iframe isolation confirmed`

### Health & isolation
- [ ] 6.5.11 Add a folder-existence health check for Familiars, surfaced in the Scrying Pool
  dashboard as a warning badge — never an exception.
  - On dashboard load (or a lightweight periodic check): `os.path.isdir(folder_path)` per
    registry row; update `health_status`; render a warning badge for `missing_folder` rows.
  - Explicitly verify the isolation guarantee from 6.5.0: deleting a Familiar's folder must not
    raise anywhere else in the engine.
  - Files to read: Scrying Pool dashboard template + route
  - Verification: delete a test Familiar's folder manually, reload the Scrying Pool, confirm a
    warning badge appears and nothing else breaks
  - Commit: `phase(6.5.11): add Familiar health check and dashboard warning badge`

### Documentation
- [ ] 6.5.12 Write the per-Familiar doc template — copied into every new Familiar's folder at
  creation time (6.5.4). This doc lives only inside that folder, is never read by Kotodama, and
  is the Familiar's complete, standalone reference (what it is, how to edit it — no dependency
  on or reference to Kotodama internals beyond "this folder is served at its own URL").
  - Files to create: `familiar_templates/FAMILIAR_README_TEMPLATE.md`
  - Commit: `docs(6.5.12): write per-Familiar documentation template`

### Phase close
- [ ] 6.5.13 Write automated tests: registry CRUD, name generator output (format/length/no-crash
  on many calls), avatar-generation fallback behavior (provider failure → placeholder, never a
  hard failure), upload endpoint validation (extension allowlist + path-traversal rejection),
  health-check behavior (missing folder → warning badge, not an exception), route isolation
  (Familiar routes never trigger `vessel_engine`'s module system or any Vessel DB call), and a
  CSP-header-present regression test on every Familiar response so this can never silently
  regress in a future refactor.
  - Commit: `phase(6.5.13): add tests for Familiar registry, naming, avatars, upload, health, isolation, security headers`

- [ ] 6.5.14 Run full test suite. Commit: `phase(6.5.14): Phase 6.5 complete — Familiar hosting operational and verified secure`

---

## Phase 7 — Neurodivergent Mode

**Goal**: ND mode baked into every vessel: DB column, session var, template conditionals, CSS file.
**Model**: Mid-tier for DB migration and renderer wiring, cheapest for CSS and template passes.

- [ ] 7.1 Add `accessibility_mode` migration to `db_init.py`.
  - Idempotent `ALTER TABLE persons ADD COLUMN accessibility_mode TEXT DEFAULT 'standard'`
  - Apply to all vessel DBs on startup.
  - Verification: `python -c "from db_init import migrate_persons_reset_columns; print('ok')"`
  - Commit: `phase(7.1): add accessibility_mode column migration to db_init.py`

- [ ] 7.2 Wire `nd_mode` into `vessel_engine/renderer.py` context.
  - On every render: `nd_mode = (person.get('accessibility_mode') == 'nd')`
  - Inject into template context.
  - Commit: `phase(7.2): inject nd_mode into renderer context`

- [ ] 7.3 Add `data-mode="{{ 'nd' if nd_mode else 'standard' }}"` to `<html>` in all base templates.
  - Files: `instances/bigyes/templates/base.html`, same for dojodesk, rayfitness,
    all `templates_forge/` base templates.
  - Commit: `phase(7.3): add data-mode attribute to all base templates`

- [ ] 7.4 Create `instances/bigyes/static/css/nd-mode.css`.
  - Scoped under `[data-mode="nd"]`. Layout reductions + visual adjustments per BigYes design.
  - Read `BIGYES_DESIGN.md` for ND palette notes (add a ND section if absent).
  - Commit: `phase(7.4): create BigYes nd-mode.css`

- [ ] 7.5 Add ND mode toggle endpoint `/api/me/accessibility-mode` to `routes/settings.py`.
  - POST: `{"mode": "nd" | "standard"}`. Writes to persons table, updates session.
  - Add test in `tests/`.
  - Commit: `phase(7.5): add accessibility mode toggle endpoint`

- [ ] 7.6 Add ND toggle UI to profile template (BigYes first, then propagate).
  - Commit: `phase(7.6): add ND toggle to BigYes profile template`

- [ ] 7.7 Repeat nd-mode.css for dojodesk and rayfitness. Commit per vessel.

- [ ] 7.8 Run test suite. Commit: `phase(7.8): Phase 7 complete — ND mode operational`

---

## Phase 8 — Babel / i18n Standard

**Goal**: Every template string wrapped in `{{ _('...') }}`. Babel pipeline operational per vessel.
**Model**: Cheapest throughout.

- [ ] 8.1 Create `babel.cfg` at repo root.
  - Targets: all `.py` files and all `**/templates/**.html` files.
  - Commit: `phase(8.1): create babel.cfg`

- [ ] 8.2 Create `scripts/babel_sync.sh`.
  - Commands: `extract`, `init <lang>`, `update`, `compile`, `all`.
  - Commit: `phase(8.2): create babel_sync.sh`

- [ ] 8.3 Run `babel_sync.sh bigyes extract`. Inspect `.pot` file. Commit `.pot` and `.po`.
  - Commit: `phase(8.3): initial Babel extraction for BigYes`

- [ ] 8.4 Audit BigYes templates for unwrapped strings.
  - Command: look for visible text not inside `{{ _('...') }}` or `{% trans %}`.
  - Wrap every violation.
  - Re-run extraction. Commit.
  - Commit: `phase(8.4): wrap all hardcoded strings in BigYes templates`

- [ ] 8.5 Repeat 8.3–8.4 for dojodesk. Commit.
- [ ] 8.6 Repeat 8.3–8.4 for rayfitness. Commit.
- [ ] 8.7 Inject `multilang_enabled` into renderer context. Commit.
- [ ] 8.8 Add language switcher UI component (hidden unless `multilang_enabled`). Commit.
- [ ] 8.9 Run test suite. Commit: `phase(8.9): Phase 8 complete — Babel standard operational`

---

## Phase 9 — Scrying Pool: Feature Library Panel

**Goal**: KamiSama can see all available modules, toggle Rune flags per vessel from the Scrying Pool.
**Model**: Mid-tier for routes, cheapest for template.

- [ ] 9.1 Add `/features` route to `kotodama_admin/routes.py`.
  - Lists all vessels with their current module flags from Runes.
  - Commit: `phase(9.1): add feature library view to Scrying Pool`

- [ ] 9.2 Add toggle endpoint: POST `/vessels/<slug>/features/<module_id>/toggle`.
  - Flips the Rune flag. Does not activate — just sets permission.
  - Commit: `phase(9.2): add module toggle endpoint to Scrying Pool`

- [ ] 9.3 Build feature library template (ENGINE_DESIGN.md tokens, not vessel tokens).
  - Commit: `phase(9.3): build feature library template in Scrying Pool`

- [ ] 9.4 Run test suite. Commit: `phase(9.4): Phase 9 complete — Feature Library in Scrying Pool`

---

## Phase 10 — Write Documentation

**Goal**: Four documents. Two are AI-facing (lean). Two are human-facing (comprehensive).
**Model**: Cheapest throughout — this is writing, not architecture.

- [ ] 10.1 Write `MODULES_AI.md` — module registry table, override contract, enable steps, test pattern.
  - Target: under 15KB.
  - Commit: `phase(10.1): write MODULES_AI.md`

- [ ] 10.2 Write `MODULES_HUMAN.md` — feature list, enable steps per module, AI prompt guides,
  new module guide, abstraction checklist.
  - Commit: `phase(10.2): write MODULES_HUMAN.md`

- [ ] 10.3 Write `ENGINEER_REFERENCE.md` — full human reference: module map, API endpoints table,
  DB schema, Runes reference, auth flow, vessel onboarding, deploy checklist.
  - This is the largest document. Write in sections, one commit per section.
  - Commit per section: `phase(10.3.x): add [section] to ENGINEER_REFERENCE.md`

- [ ] 10.4 Trim `architecture.md` to under 30KB — remove narrative, keep structural facts.
  - Move any narrative content to ENGINEER_REFERENCE.md.
  - Commit: `phase(10.4): trim architecture.md to structural-only`

- [ ] 10.5 Commit: `phase(10.5): Phase 10 complete — all documentation written`

---

## Phase 11 — Design Language Handoff System

**Goal**: Formalise the design language file format so Claude Design (or any design AI)
can produce it and it can be dropped onto a fresh vessel with minimal friction.

- [ ] 11.1 Update `BIGYES_DESIGN.md` to include:
  - Structured `tokens.json` block (all design tokens in one extractable JSON)
  - ND Mode section (palette, layout directives)
  - Commit: `phase(11.1): update BIGYES_DESIGN.md with tokens.json block and ND section`

- [ ] 11.2 Create `templates_forge/VESSEL_DESIGN_TEMPLATE.md` — the blank template that
  Claude Design fills in for any new vessel.
  - Commit: `phase(11.2): create VESSEL_DESIGN_TEMPLATE.md in templates_forge/`

- [ ] 11.3 Create `scripts/apply_design.py` — reads `tokens.json` from a design doc,
  writes `tokens.css` and patches `tailwind.config.js`.
  - Usage: `python scripts/apply_design.py <vessel_slug> <path_to_design_doc.md>`
  - Commit: `phase(11.3): create apply_design.py script`

- [ ] 11.4 Test `apply_design.py` against BigYes design doc. Verify tokens.css is identical to current.
  - Commit: `phase(11.4): verify apply_design.py against BigYes — Phase 11 complete`

---

## Phase 12 — Git Push & Production Verification

**Goal**: All changes are live in production and verified.
**Follow GIT_WORKFLOW.md exactly.**

- [ ] 12.1 Push each vessel submodule (bigyes, dojodesk, rayfitness) — vessel first, always.
- [ ] 12.2 Push parent pointer updates.
- [ ] 12.3 Verify production via `/health` endpoint — confirm git_sha matches `git rev-parse HEAD`.
- [ ] 12.4 Smoke test each vessel — login, dashboard, one CRUD op, one finance op.
- [ ] 12.5 Commit: `phase(12.5): Phase 12 complete — production verified`

---

## Appendix A — Microstep Rules (read if splitting a step)

1. Each microstep affects at most 2 files and ~250 lines of new/modified code.
2. If a step grows, split it. Number the split: 2.4a, 2.4b.
3. Update this file with the split before executing.
4. Every microstep ends with a verification command and a git commit.
5. Never skip verification. A broken intermediate state is worse than stopping.

## Appendix B — Model Selection Quick Reference

| Task | Model |
|---|---|
| Reading, searching, grep | Cheapest |
| Documentation, MODULE.md | Cheapest |
| Simple CRUD, tests | Cheapest |
| CSS, Tailwind | Cheapest |
| Multi-file refactoring | Mid |
| New routes with auth/validation | Mid |
| DB schema, migrations | Mid |
| Architectural decisions | Mid |
| Security review | Highest |

## Appendix C — Emergency Stop Procedure

If token/usage limits are approaching mid-microstep:
1. Do not start the next microstep.
2. If current work is syntactically valid: commit it with `[PARTIAL]` prefix.
3. Update SESSION_STATE.md immediately.
4. Stop. Do not continue in the same session.
The next session (any AI) reads SESSION_STATE.md and resumes from the exact recorded point.
