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

- [ ] 6.3a Replace hardcoded hex colors in high-impact files.
  - Files: admin.html (83 hex), classes.html (39 hex), ensemble_room.html (41 hex)
  - Strategy: Find each `#[0-9a-fA-F]{3,6}` and map to appropriate CSS var (--bg, --ink, --yes, --tomato, --night)
  - Commit: `phase(6.3a): replace hex colors in admin.html, classes.html, ensemble_room.html`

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

- [ ] 6.7 Update `templates_forge/` base templates to include the CSS file chain in the correct order:
  `tokens.css` → `components.css` → `layout.css` → `nd-mode.css` → `overrides.css`
  - Commit: `phase(6.7): update templates_forge base to include CSS chain`

- [x] 6.8a Run test suite. Verified 2026-07-16: `python -m pytest tests/ -q` → 50 passed, matches
  pre-Phase-1 baseline exactly. No regressions from any Phase 6 work.
  Commit: `phase(6.8a): test suite verified, no regressions`

- [ ] 6.8b Visual inspection of each vessel — deferred 2026-07-16, not yet done. Do not mark Phase 6
  complete until this runs and the known gaps below are resolved or explicitly accepted:
  - BigYes: `components.css` and `layout.css` are committed but empty (0 bytes) — no real CSS yet.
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

- [ ] 6.9c Known bug reported by user 2026-07-16: **volunteer shifts feature not working
  properly** in BigYes. Not yet investigated — unrelated to the CSS relocation work. User wants
  BigYes fully working before it's used as source material for a reusable "theatre" vessel
  template (same pattern as rayfitness → "gym" template).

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
