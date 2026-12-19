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

> **Retroactive audit note (2026-10-31):** Phases 1-3 below were checked off `[x]` today
> after a filesystem/grep audit (not a full line-by-line code review) confirmed the real
> deliverables exist: `vessel_engine/db/{roster,schedule,finance,comms,activity,_helpers,bigyes/}.py`,
> `vessel_engine/routes/{auth,roster,schedule,finance,comms,settings,bigyes,_helpers}.py`,
> and comment-standard docstrings/section headers in the Phase 3 target files — none of this
> had ever been ticked off despite being shipped, likely during an earlier session that
> forgot to update this file. Flagging this so the gap doesn't recur: completed work must be
> ticked off in the same session it ships, not left for a later retroactive sweep.

**Goal**: Break `vessel_engine/db_helpers.py` (3,104 lines) into domain modules.
**Strategy**: Move-first, clean-second. Step 1.x moves functions. Step 1.x+1 applies comment standard.
**Risk**: Low — additive. `db/__init__.py` re-exports everything for backward compat.
**Model**: Mid-tier for moves (multi-file), cheapest for doc passes.

### Pre-phase verification
- [x] 1.0 Run `pytest tests/ -x -q` — confirm baseline passes. Record result in SESSION_STATE.md.
  - Files to read: none
  - Command: `cd instances/bigyes && pytest ../../tests/ -x -q 2>&1 | tail -20`
  - Verification: all tests pass (or known failures are documented)

### Create structure
- [x] 1.1 Create `vessel_engine/db/` directory with empty `__init__.py` and subdirectory `bigyes/`.
  - Files to create: `vessel_engine/db/__init__.py`, `vessel_engine/db/bigyes/__init__.py`
  - Content: empty (just the directory structure)
  - Verification: `ls vessel_engine/db/` shows the structure
  - Commit: `phase(1.1): scaffold vessel_engine/db/ directory structure`

### Roster domain
- [x] 1.2 Create `vessel_engine/db/roster.py` — move all client/trainer/person functions.
  - Source lines in db_helpers.py: `get_clients`, `get_client`, `create_client`, `update_client`,
    `get_trainers`, `create_trainer`, `get_clients_as_users`, `update_client_extended`,
    `soft_delete_members_bulk`, `restore_bulk`, `revive_soft_deleted_client`,
    `revive_and_overwrite_soft_deleted_client`
  - Also move: `_db`, `_p` helpers (they go into `vessel_engine/db/_helpers.py`, shared)
  - Files to read first: `vessel_engine/db_helpers.py` lines 1-100 (helpers), 32-76 (clients), 77-108 (trainers), 836-928 (extended), 419-586 (soft delete)
  - Verification: `python -c "from vessel_engine.db.roster import get_clients; print('ok')"`
  - Commit: `phase(1.2): move roster CRUD to vessel_engine/db/roster.py`

- [x] 1.3 Apply comment standard to `vessel_engine/db/roster.py`.
  - Model: cheapest available
  - Task: add/revise docstrings per AI_LAWS.md Section 4. No logic changes.
  - Verification: read the file top-to-bottom, confirm every function has a compliant docstring
  - Commit: `phase(1.3): apply comment standard to db/roster.py`

### Schedule domain
- [x] 1.4 Create `vessel_engine/db/schedule.py` — move classes/attendance/belt/terms functions.
  - Source: `get_classes`, `get_class`, `create_class`, `update_class`, `get_schedule_by_day`,
    `record_attendance`, `get_attendance`, `get_belt_promotions`, `record_promotion`,
    `get_belt_distribution`, `get_client_current_belt`, `get_terms`, `upsert_term`,
    `seed_default_terms`, `_ensure_terms_schema`, `get_weekly_calendar`,
    `get_attendance_for_class`, `get_attendance_stats`, `get_enrolled_members_for_class`
  - Files to read first: db_helpers.py lines 123-280 (attendance/belt/terms), 225-280 (classes), 1120-1210 (calendar/enrolled)
  - Verification: `python -c "from vessel_engine.db.schedule import get_classes; print('ok')"`
  - Commit: `phase(1.4): move schedule/attendance/belt CRUD to vessel_engine/db/schedule.py`

- [x] 1.5 Apply comment standard to `vessel_engine/db/schedule.py`.
  - Model: cheapest available
  - Commit: `phase(1.5): apply comment standard to db/schedule.py`

### Finance domain
- [x] 1.6 Create `vessel_engine/db/finance.py` — move ledger/payments/KPI functions.
  - Source: `get_ledger`, `create_ledger_entry`, `get_financial_kpi`, `get_dashboard_stats`,
    `get_member_payments`, `create_member_payment`, `mark_payment_status`,
    `mark_member_payment_status`, `get_payment_summary_kpi`, `get_clients_with_payment_info`,
    `create_expense`, `get_expenses`, `get_recurring_expenses_summary`, `get_reporting_kpi`,
    `_payment_table_exists`, `_ledger_table` helper
  - Files to read first: db_helpers.py lines 336-410 (ledger/KPI), 929-1120 (payments), 1356-1651 (expenses/reporting)
  - Verification: `python -c "from vessel_engine.db.finance import get_ledger; print('ok')"`
  - Commit: `phase(1.6): move finance/payments/KPI CRUD to vessel_engine/db/finance.py`

- [x] 1.7 Apply comment standard to `vessel_engine/db/finance.py`.
  - Model: cheapest available
  - Commit: `phase(1.7): apply comment standard to db/finance.py`

### Communications domain
- [x] 1.8 Create `vessel_engine/db/comms.py` — move inbox/messaging functions.
  - Source: `send_inbox_message`, `get_inbox_messages`, `get_inbox_unread_count`,
    `mark_inbox_message_read`, `add_inbox_reply`, `_ensure_inbox_schema`
  - Files to read first: db_helpers.py lines 1212-1355
  - Verification: `python -c "from vessel_engine.db.comms import get_inbox_messages; print('ok')"`
  - Commit: `phase(1.8): move inbox/messaging CRUD to vessel_engine/db/comms.py`

- [x] 1.9 Apply comment standard to `vessel_engine/db/comms.py`.
  - Model: cheapest available
  - Commit: `phase(1.9): apply comment standard to db/comms.py`

### Activity domain
- [x] 1.10 Create `vessel_engine/db/activity.py` — move audit log, callboard, email log functions.
  - Source: `log_action`, `get_activity_log`, `save_callboard_log`, `get_callboard_logs`,
    `get_callboard_log_detail`, `get_inbox_activity`, `get_email_logs`, `save_email_log`,
    `get_email_templates`, `upsert_email_template`
  - Files to read first: grep db_helpers.py for these function names to find line numbers
  - Verification: `python -c "from vessel_engine.db.activity import log_action; print('ok')"`
  - Commit: `phase(1.10): move activity/audit/email-log CRUD to vessel_engine/db/activity.py`

- [x] 1.11 Apply comment standard to `vessel_engine/db/activity.py`.
  - Model: cheapest available
  - Commit: `phase(1.11): apply comment standard to db/activity.py`

### BigYes domain
- [x] 1.12 Create `vessel_engine/db/bigyes/shows.py` — shows and show types.
  - Source: `get_show_types`, `get_shows`, `create_show`, `update_show`, `delete_show`, `delete_all_shows`
  - Files to read first: db_helpers.py lines 587-675
  - Verification: `python -c "from vessel_engine.db.bigyes.shows import get_shows; print('ok')"`
  - Commit: `phase(1.12): move BigYes shows CRUD to vessel_engine/db/bigyes/shows.py`

- [x] 1.13 Create `vessel_engine/db/bigyes/shifts.py` — volunteer shifts.
  - Source: `get_shifts`, `assign_shift`, `respond_shift`, `get_student_shifts`,
    `_ensure_shift_status_col`, `_ensure_bar_slots`
  - Files to read first: db_helpers.py lines 676-835
  - Verification: `python -c "from vessel_engine.db.bigyes.shifts import get_shifts; print('ok')"`
  - Commit: `phase(1.13): move BigYes shifts CRUD to vessel_engine/db/bigyes/shifts.py`

- [x] 1.14 Create `vessel_engine/db/bigyes/challenges.py` — full challenge lifecycle.
  - Source: `get_pending_challenges`, `get_all_challenges`, `post_challenge`, `accept_challenge`,
    `submit_challenge_response`, `get_challenge_responses`, `rate_challenge_response`,
    `resolve_challenge_winner`, `close_challenge`, `delete_challenge`, `_ensure_challenge_schema`
  - Files to read first: db_helpers.py lines 1652-2238
  - Verification: `python -c "from vessel_engine.db.bigyes.challenges import get_all_challenges; print('ok')"`
  - Commit: `phase(1.14): move BigYes challenges CRUD to vessel_engine/db/bigyes/challenges.py`

- [x] 1.15 Create `vessel_engine/db/bigyes/trophies.py` — trophy/achievement system.
  - Source: `get_student_trophies`, `get_all_trophies`, `_check_and_award_trophies`,
    `_ensure_trophy_schema` and remaining functions after line 2239
  - Files to read first: db_helpers.py from line 2239 to end
  - Verification: `python -c "from vessel_engine.db.bigyes.trophies import get_all_trophies; print('ok')"`
  - Commit: `phase(1.15): move BigYes trophies CRUD to vessel_engine/db/bigyes/trophies.py`

### Backward-compat shim + shared helpers
- [x] 1.16 Create `vessel_engine/db/_helpers.py` — shared private helpers.
  - Move: `_db(tenant)`, `_p(tenant)`, `_ledger_table(tenant)`, `_table_exists`, `_ensure_soft_delete_cols`
  - These are imported by all domain modules above
  - Verification: all domain modules still import cleanly
  - Commit: `phase(1.16): extract shared DB helpers to vessel_engine/db/_helpers.py`

- [x] 1.17 Build `vessel_engine/db/__init__.py` — full re-export shim.
  - Import and re-export every public function from all domain modules
  - Goal: `from vessel_engine.db_helpers import get_clients` still works via the shim
  - Files to read: all new domain modules created in 1.2–1.15
  - Verification: `python -c "from vessel_engine.db import get_clients, get_ledger, log_action; print('ok')"`
  - Commit: `phase(1.17): build backward-compat re-export shim in vessel_engine/db/__init__.py`

### Phase 1 close
- [x] 1.18 Update all existing imports from `vessel_engine.db_helpers` to `vessel_engine.db`.
  - **Audit finding (2026-10-31):** no live code imports `db_helpers` anymore — the one grep
    hit (`vessel_engine/db/finance.py:485`) is a trailing code comment ("was missing in
    db_helpers"), not an import. However the old 3104-line `vessel_engine/db_helpers.py`
    file itself was never deleted — see new item 4.6 below.

- [x] 1.19 Run full test suite. Fix any breakage before proceeding to Phase 2.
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
- [x] 2.0 Confirm Phase 1 is complete and tests pass. Read SESSION_STATE.md.

### Create structure
- [x] 2.1 Create `vessel_engine/routes/` package.
  - Files to create: `vessel_engine/routes/__init__.py` (defines `vessel_bp`), empty module files
  - Move `vessel_bp = Blueprint('vessel', __name__)` from `routes.py` into `routes/__init__.py`
  - Module files (empty stubs): `auth.py`, `roster.py`, `schedule.py`, `finance.py`,
    `comms.py`, `settings.py`, `bigyes.py`
  - Verification: `python -c "from vessel_engine.routes import vessel_bp; print(vessel_bp.name)"`
  - Commit: `phase(2.1): scaffold vessel_engine/routes/ package`

### Auth routes
- [x] 2.2 Move auth routes → `vessel_engine/routes/auth.py`.
  - Source: `login`, `logout`, `forgot_password`, `reset_password`, `set_locale`
  - Also move: `_actor()` helper
  - Source lines: routes.py 70-90 (actor), 229-508 (auth/locale routes)
  - Verification: `python -c "from vessel_engine.routes.auth import login; print('ok')"`
  - Commit: `phase(2.2): move auth routes to vessel_engine/routes/auth.py`

- [x] 2.3 Apply comment standard to `routes/auth.py`. Model: cheapest.
  - Commit: `phase(2.3): apply comment standard to routes/auth.py`

### Roster routes
- [x] 2.4 Move roster routes → `vessel_engine/routes/roster.py`.
  - Source: `clients`, `client_new`, `client_edit`, `trainers`, `trainer_new`, `trainer_edit`
  - Also: bulk upload, soft-delete, restore endpoints
  - Source lines: routes.py 575-759 (clients/trainers) + bulk ops (search for bulk/restore)
  - Verification: `python -c "from vessel_engine.routes.roster import clients; print('ok')"`
  - Commit: `phase(2.4): move roster routes to vessel_engine/routes/roster.py`

- [x] 2.5 Apply comment standard to `routes/roster.py`. Model: cheapest.
  - Commit: `phase(2.5): apply comment standard to routes/roster.py`

### Schedule routes
- [x] 2.6 Move schedule routes → `vessel_engine/routes/schedule.py`.
  - Source: `attendance`, `classes`, `class_new`, `class_edit`, `belt_system`,
    `belt_history`, `belt_promote`
  - Source lines: routes.py 764-1185
  - Verification: `python -c "from vessel_engine.routes.schedule import attendance; print('ok')"`
  - Commit: `phase(2.6): move schedule/attendance/belt routes to vessel_engine/routes/schedule.py`

- [x] 2.7 Apply comment standard to `routes/schedule.py`. Model: cheapest.
  - Commit: `phase(2.7): apply comment standard to routes/schedule.py`

### Finance routes
- [x] 2.8 Move finance routes → `vessel_engine/routes/finance.py`.
  - Source: `financials`, `financial_new`, `payment_new`, `payment_mark`,
    `member_mark_payment`, `api_message_unpaid`, `reporting`, `reporting_expense_new`
  - Source lines: routes.py 1190-1400
  - Verification: `python -c "from vessel_engine.routes.finance import financials; print('ok')"`
  - Commit: `phase(2.8): move finance/payments/reporting routes to vessel_engine/routes/finance.py`

- [x] 2.9 Apply comment standard to `routes/finance.py`. Model: cheapest.
  - Commit: `phase(2.9): apply comment standard to routes/finance.py`

### Communications routes
- [x] 2.10 Move comms routes → `vessel_engine/routes/comms.py`.
  - Source: all inbox, messaging, callboard, email log, and email template routes
  - Search: `grep -n "inbox\|callboard\|email_log\|email_template\|messaging" vessel_engine/routes.py`
  - Verification: `python -c "from vessel_engine.routes.comms import *; print('ok')"`
  - Commit: `phase(2.10): move comms/inbox/callboard routes to vessel_engine/routes/comms.py`

- [x] 2.11 Apply comment standard to `routes/comms.py`. Model: cheapest.
  - Commit: `phase(2.11): apply comment standard to routes/comms.py`

### Settings routes
- [x] 2.12 Move settings routes → `vessel_engine/routes/settings.py`.
  - Source: `profile`, `switch_role`, `switch_view`, `activity_log`, `terms` routes
  - Also: `_can_switch_view`, `_ensure_owner_client` helpers
  - Source lines: routes.py 1401-1570 (role/view switch) + profile + activity
  - Verification: `python -c "from vessel_engine.routes.settings import *; print('ok')"`
  - Commit: `phase(2.12): move profile/settings/role-switch routes to vessel_engine/routes/settings.py`

- [x] 2.13 Apply comment standard to `routes/settings.py`. Model: cheapest.
  - Commit: `phase(2.13): apply comment standard to routes/settings.py`

### BigYes routes
- [x] 2.14 Move BigYes-specific routes → `vessel_engine/routes/bigyes.py`.
  - Source: all backstage, callboard, ensemble_room, challenges, trophies, shifts, shows,
    performers, scene_library routes
  - Search: `grep -n "backstage\|ensemble\|challenge\|trophy\|shift\|show\|performer\|scene" vessel_engine/routes.py`
  - Also move: `_build_bigyes_context` (the 120-line context builder currently at line 103)
  - Verification: `python -c "from vessel_engine.routes.bigyes import *; print('ok')"`
  - Commit: `phase(2.14): move BigYes-specific routes to vessel_engine/routes/bigyes.py`

- [x] 2.15 Apply comment standard to `routes/bigyes.py`. Model: cheapest.
  - Commit: `phase(2.15): apply comment standard to routes/bigyes.py`

### Wire everything together
- [x] 2.16 Build `vessel_engine/routes/__init__.py` — import all sub-modules so routes register.
  - Pattern: each sub-module does `from vessel_engine.routes import vessel_bp` and decorates with it
  - `__init__.py` imports each sub-module to trigger registration
  - Verification: `python -c "from vessel_engine.routes import vessel_bp; print(len(vessel_bp.deferred_functions), 'deferred registrations')"`
  - Commit: `phase(2.16): wire all route sub-modules in vessel_engine/routes/__init__.py`

- [x] 2.17 Update `app.py` import from `vessel_engine.routes` (no change needed if __init__ exports vessel_bp).
  - Verification: `python -c "from app import create_app; app = create_app(); print('ok')"`
  - Commit: `phase(2.17): verify app factory imports resolve after routes decomposition`

### Extract context builder
- [x] 2.18 Create `vessel_engine/context.py` — extract `_build_bigyes_context` and any other
  vessel context builder functions from routes.
  - Move out of `routes/bigyes.py` into `vessel_engine/context.py`
  - Update import in `routes/bigyes.py`
  - Verification: `python -c "from vessel_engine.context import _build_bigyes_context; print('ok')"`
  - Commit: `phase(2.18): extract vessel context builders to vessel_engine/context.py`

### Phase 2 close
- [x] 2.19 Run full test suite. Fix any breakage.
  - Command: `pytest tests/ -x -q`
  - Commit: `phase(2.19): Phase 2 complete — routes decomposition verified`
  - **Audit finding (2026-10-31):** same pattern as 1.18 — the old 4860-line
    `vessel_engine/routes_old.py` was never deleted and is not imported/registered by any
    live blueprint (confirmed via grep for `routes_old` imports — zero hits). Two live files
    reference it only in historical comments (`modules/shifts/routes.py`, `routes/_helpers.py`).
    See new item 4.6 below.

---

## Phase 3 — Apply Comment Standard (Engine Core)

**Goal**: All engine files not yet touched in Phase 1-2 get compliant docstrings.
**Model**: Cheapest available throughout.
**Files**: `vessel_engine/auth.py`, `vessel_engine/renderer.py`, `vessel_engine/context.py`,
           `app.py`, `database.py`, `db_init.py`, `shared_backend/` modules.

- [x] 3.1 Apply comment standard to `vessel_engine/auth.py`. Commit.
- [x] 3.2 Apply comment standard to `vessel_engine/renderer.py`. Commit.
- [x] 3.3 Apply comment standard to `vessel_engine/context.py`. Commit.
- [x] 3.4 Apply comment standard to `database.py` and `db_init.py`. Commit.
- [x] 3.5 Apply comment standard to `shared_backend/auth/crypto.py` and `permissions.py`. Commit.
- [x] 3.6 Apply comment standard to `shared_backend/services/`. Commit.
- [x] 3.7 Apply comment standard to `kotodama_admin/routes.py`. Commit.
- [x] 3.8 Run test suite. Commit: `phase(3.8): Phase 3 complete — comment standard applied engine-wide`

---

## Phase 4 — Dead Code Cleanup

**Goal**: Remove orphan files, consolidate redundant code.
**Model**: Cheapest for search/audit, mid for any logic consolidation.

- [x] 4.1 **CONFIRMED DONE (retroactive audit 2026-10-31).** `vessel_engine/skiils.py` does not exist in the repo.
  - Verify it is not imported anywhere: `grep -rn "skiils" --include="*.py" .`
  - Commit: `phase(4.1): delete orphan vessel_engine/skiils.py`

- [x] 4.2 **CONFIRMED DONE (retroactive audit 2026-10-31).** `initialize_tables.py` does not exist; `db_init.py` is the sole init path.
  - Read both files. Check if `initialize_tables.py` is called anywhere.
  - Decision: if fully superseded, delete it. If still called, fold its logic into `db_init.py`.
  - Commit: `phase(4.2): consolidate/remove initialize_tables.py`

- [x] 4.3 **CONFIRMED DONE (retroactive audit 2026-10-31).** `db.sqlite` does not exist in the repo.
  - Command: `git rm db.sqlite`
  - Verify it is in `.gitignore` so it doesn't reappear.
  - Commit: `phase(4.3): remove empty db.sqlite, ensure gitignore covers it`

- [ ] 4.4 Audit `backup_cron.py` vs `vessel_backup_restore.py` for overlap. Remove or consolidate.
  - **Still genuinely open (confirmed 2026-10-31)**: both files exist, untouched.
- [ ] 4.6 **NEW (found during 2026-10-31 retroactive audit of Phases 1-2).** Delete the two
  orphaned pre-refactor monolith files, now fully superseded and unimported by any live code:
  `vessel_engine/db_helpers.py` (3104 lines) and `vessel_engine/routes_old.py` (4860 lines).
  - Verify zero live imports first: `grep -rn "db_helpers\|routes_old" --include="*.py" .`
    (expect only comment references in `db/finance.py`, `modules/shifts/routes.py`,
    `routes/_helpers.py` — no `import` statements).
  - Run full test suite after deleting. Commit: `chore(4.6): remove dead pre-refactor
    monoliths (db_helpers.py, routes_old.py)`
  - Commit: `phase(4.4): resolve backup module overlap`

- [ ] 4.5 Run test suite. Commit: `phase(4.5): Phase 4 complete — dead code removed` (blocked on 4.4 and 4.6)

---

## Phase 5 — Module System Foundation

**Goal**: Build `vessel_engine/modules/` with registry, contract, and `@require_feature` decorator.
**Model**: Mid-tier for registry architecture, cheapest for individual module scaffolding.

- [x] 5.1 **DONE 2026-06-19 (production a847fef).** Create `vessel_engine/modules/` directory.
  - Files: `__init__.py`, `_registry.py`
  - `_registry.py`: `MODULES` dict, `feature_enabled(tenant, feature)`, `@require_feature(feature)` decorator
  - Verification: `python -c "from vessel_engine.modules._registry import require_feature; print('ok')"`
  - Commit: `phase(5.1): create vessel_engine/modules/ with registry and require_feature`

- [x] 5.2 **DONE 2026-06-19.** Create module scaffold script `scripts/scaffold_module.py`.
  - Creates the directory structure for a new module from a template:
    `__init__.py`, `db.py`, `routes.py`, `tests/test_db.py`, `tests/test_routes.py`, `MODULE.md`
  - Usage: `python scripts/scaffold_module.py <module_id>`
  - Verification: `python scripts/scaffold_module.py test_module && ls vessel_engine/modules/test_module/`
  - Commit: `phase(5.2): create scaffold_module.py script`

- [x] 5.3 **DONE 2026-06-19.** Create `scripts/enable_module.py`.
  - Reads module's `DEFAULT_CONFIG`, writes keys to vessel Runes, runs `db.run_migrations(tenant)`,
    runs `babel_sync.sh <slug> all`
  - Usage: `python scripts/enable_module.py <vessel_slug> <module_id>`
  - Verification: dry-run against bigyes for messaging module (not yet existing — verify script logic only)
  - Commit: `phase(5.3): create enable_module.py script`

- [x] 5.4 **DONE 2026-06-19.** Migrate existing BigYes features into modules — scaffold only (no logic yet):
  Create empty module directories for: `messaging`, `payments`, `scheduling`,
  `attendance`, `belt_system`, `challenges`, `trophies`, `shows`, `shifts`
  - Command: run `scaffold_module.py` for each
  - Commit: `phase(5.4): scaffold all known modules`

- [x] 5.5 **DONE 2026-06-19 (b09199d).** Migrate `challenges` logic from `db/bigyes/challenges.py` + `routes/bigyes.py` into
  `vessel_engine/modules/challenges/` (db.py + routes.py).
  - This is the first real module migration — use it to prove the pattern.
  - The source functions are already isolated in Phase 1-2, so this is a copy + register.
  - Add `@require_feature('challenges')` to all challenge routes.
  - Verification: feature works with `features.challenges = true` in bigyes Runes
  - Commit: `phase(5.5): migrate challenges into vessel_engine/modules/challenges/`

- [x] 5.6 **DONE 2026-06-19 (8a89b5d).** Migrate `trophies` into `vessel_engine/modules/trophies/`. Same pattern as 5.5.
  - Commit: `phase(5.6): migrate trophies into vessel_engine/modules/trophies/`

- [x] 5.7 **DONE 2026-06-19 (f592db8).** Migrate `shifts` (volunteer shifts) into `vessel_engine/modules/shifts/`.
  - Commit: `phase(5.7): migrate shifts into vessel_engine/modules/shifts/`

- [x] 5.8 **DONE 2026-06-19 (f592db8).** Write `MODULE.md` for challenges, trophies, shifts. Model: cheapest.
  - Commit: `phase(5.8): write MODULE.md for challenges, trophies, shifts`

- [x] 5.9 **DONE 2026-06-19 (263f344).** Write tests for challenges module (if not already present). Model: cheapest.
  - Commit: `phase(5.9): add tests for challenges module`

- [x] 5.10 **DONE 2026-06-19 (a847fef).** Run test suite. Commit: `phase(5.10): Phase 5 complete — module system operational`
  - Note (2026-10-30): the checkboxes above were left unticked in this file despite shipping — see `phase5_complete.md` in project memory for the full commit chain. Corrected here so a fresh session doesn't re-attempt 5.1-5.10.

- [x] 5.11 **DONE 2026-10-29.** Formalize `_registry.py`'s `MODULES` dict as the single
  source of truth (challenges, trophies — un-commented, was never actually enforced at
  runtime so this changed nothing live — shifts (new, closes a real nav-404 gap), plus
  `wealth_tapestry`/`client_crud` as `"core": True`). Added `feature_enabled(tenant, feature_id)`
  as a Jinja global (`vessel_engine/renderer.py` — `app.jinja_env.globals` alone doesn't
  survive `current_app.jinja_env.overlay()` in this codebase). Wrapped the Volunteer Shifts
  nav link with a fail-open `{% if (feature_enabled is not defined) or feature_enabled(...) %}`
  check. Verified live: BigYes's stored Runes already has `shifts`/`challenges` true, sidebar
  renders clean, no console errors. **One manual step still outstanding for Alex**: restart
  local Flask + reload the admin dashboard once, to confirm the global renders clean outside
  the fail-open fallback.
  - Commit: `phase(5.11): formalize module registry, add feature_enabled() Jinja global + shifts nav gating`

- [x] 5.12 **DONE 2026-10-30, shipped to production (d932482 / a1a2dff).** Scaffold + migrate
  a genuinely new module, `class_tracker` (`vessel_engine/modules/class_tracker/`) — session
  notes, per-student notes, self-eval, following the challenges/trophies pattern exactly:
  `db.py` (4-table schema incl. a real `class_sessions` table), `routes.py` (7
  `@require_feature('class_tracker')`-gated routes, teacher access scoped to own classes via
  `_teacher_owns_class()`), `MODULE.md`, tests. Registered `default_enabled: False` (new to
  every vessel, unlike challenges/shifts/trophies). Full design + every assumption in
  `class-tracker-feature.md` (project memory).
  - Commit: `phase(5.12): add class_tracker module (session/student notes, self-eval)`

- [x] 5.13 **DONE 2026-10-30, shipped to production.** Ensemble Room + profile.html UI for
  `class_tracker`: Session Notes modal, per-student "Add a note" (student drawer), `#self-eval`
  section in `profile.html`. Caught and fixed a real IIFE-scoping bug along the way
  (`window.openModal`/`window.closeModal` — inline `onclick` attrs run in global scope, plain
  `function` declarations inside `ensemble_room.html`'s top-level IIFE are invisible to them).
  Separately caught and fixed a real discoverability bug, not part of the original build: the
  roster table's rows had no click handler at all — `openStudentDrawer()` was only reachable via
  the search bar — so "Add a note" was invisible even with the module enabled.
  - Commit: `phase(5.13): wire class_tracker into Ensemble Room + profile.html, fix roster-row click handler`

- [x] 5.14 **DONE 2026-10-30, shipped to production.** New dedicated review page,
  `GET /backstage/class-reports` (`class_reports.html`) — per-class attendance, full session-
  notes history (not just today), per-student note breakdown. Visible to `teacher` (own classes
  only) and `stage_manager`/`owner` (all classes). **Private-note visibility is enforced
  server-side**, not just hidden client-side: `get_session_notes_for_class()` /
  `get_student_notes_for_class()` in `class_tracker/db.py` return a `private` note only to its
  authoring teacher or an unrestricted (`stage_manager`/`owner`) viewer — a different teacher on
  the same class never sees it. This was a live correction mid-build (Alex: "Other teachers
  should not be able to see private notes left by the teacher about a student marked as
  private") — verified directly in the shipped code, not just taken on report. Known gap, not
  introduced here: the attendance "absent" count always reads 0, since the existing attendance
  endpoint never writes an absent row.
  - Commit: `phase(5.14): add class-reports review page with server-side private-note filtering`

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
  - **RESOLVED, 2026-08-19 (Session 10, during 6.10):** the "New follow-up item" above (a real
    Flask route serving `instances/<slug>/static/<path:filename>`) is done. `app.py` now sets
    `static_folder=None` and registers a tenant-aware replacement at the `static` endpoint
    (checks `instances/<slug>/static/` first when `g.tenant` is set, falls back to app-root
    `static/`), covered by `tests/test_vessel_static.py` (4 tests: vessel CSS served, missing
    file 404s cleanly, admin-panel/no-tenant fallback, cross-tenant isolation). Confirmed live
    via browser network tab: all 5 CSS files (tokens/components/layout/nd-mode/overrides) now
    return 200 on both `/dashboard` and `/profile`.
    The local `:root` REVERT blocks added above (in admin.html, classes.html,
    ensemble_room.html) are now redundant — the real `<link>` chain works — but are left in
    place as-is: their values are correct (unlike the unrelated login.html circular-var bug
    also found and fixed this session), so they're inert duplication, not a live bug. Cleanup
    (deleting the three blocks) is optional and non-blocking; not scheduled as its own
    microstep to avoid opening a new side-quest before Phase 6 closes.

- [ ] 6.3b Replace inline `style=` attributes in admin.html.
  - File: admin.html (595 `style="` occurrences across 583 lines; file is 5078 lines)
  - Strategy: Convert inline styles to Tailwind utility classes where possible; move complex styles to overrides.css
  - Commit: `phase(6.3b): replace inline styles in admin.html with Tailwind utilities`

  **SPLIT INTO SUB-MICROSTEPS (2026-07-31, Session 8) — per AI_LAWS Rule S2.**
  The original "~250–300 lines of changes" estimate was low: 583 lines of admin.html carry a
  `style=` attribute, so a single pass is roughly double the 250-line cap Rule S2 sets. Split
  into six sub-microsteps below, each independently committable and browser-verifiable.

  **Pre-work findings that shape this split (verified 2026-07-31 by grep against the file):**
  - **6.3a already did the hex→var work here.** Inline styles are now almost entirely
    `var(--by-*)`: 222 `--by-ink`, 144 `--by-ink-3`, 106 `--by-bg`, 69 `--by-ink-2`,
    44 `--by-bd`, 37 `--by-ink-4`, 34 `--by-tomato`, 25 each `--by-yes`/`--by-bg-3`,
    23 `--by-bg-2`, plus a long tail. Only **4 raw hex values** remain inside inline styles
    (`#FBBF24` ×2, `#F472B6`, `#818CF8`) — these are chart/avatar-tint values, check against
    6.3a's documented exception list before converting.
  - **Only 3 inline styles are Jinja-dynamic** (`style="...{{ ... }}..."`). Conversion risk from
    template expressions is therefore near zero — the risk is CSS ordering, not Jinja.
  - **Property mix is overwhelmingly color**: `color:` 389, `background:` 214,
    `border-color:` 111 — i.e. ~72% of all declarations map onto Tailwind color utilities the
    config already knows about. Layout properties (`width`, `padding`, `display`, `flex`) are a
    small minority and several belong in `overrides.css`, not a utility class.
  - **Tailwind here is the browser CDN JIT** (`cdn.tailwindcss.com?plugins=forms`), configured
    by an inline `tailwind.config` object at admin.html lines 13–44 that maps utility names onto
    `var(--by-*)`. This is *not* the broken external-CSS-chain situation from 6.3a — the CDN
    genuinely loads and the `--by-*` tokens genuinely resolve (they come from the local `:root`
    block that 6.3a's revert restored, lines 58–459). Tailwind utilities are therefore a real,
    working conversion target here in a way `instances/<vessel>/static/*.css` still is not.
  - **The config is incomplete relative to what the markup actually uses — but less so than a
    first pass suggests. Corrected 2026-07-31 after reading the `:root` block (lines 69–95):**
    - `--by-bd` (44×), `--by-bd-thick` (16×), `--by-bd-soft`, `--by-bd-dash` are **border
      shorthands, not colors** (`--by-bd:1px solid var(--by-ink)`). A `borderColor` config entry
      for them would emit `border-color:1px solid #141210` — invalid CSS. Correct conversion is
      to split the shorthand: `border:var(--by-bd)` → `border border-by-ink`;
      `border:var(--by-bd-thick)` (1.5px) → `border-[1.5px] border-by-ink`;
      `--by-bd-soft` → `border border-by-bg-3`. No config change needed for any of them.
    - `--by-sh-1` (9×) is `4px 4px 0 0 var(--by-ink)` — **already in the config** as
      `boxShadow['by-hard']`. Use `shadow-by-hard`. Likewise `--by-sh-yes` → `shadow-by-hard-yes`.
      No config change needed.
    - `--by-f-display/-sans/-body/-mono` (27×) already map to the config's `fontFamily`
      display/sans/body/mono. Use `font-display`/`font-sans`/`font-body`/`font-mono`.
      No config change needed.
    - **Genuinely missing, and the only additions 6.3b-1 makes** — all colors:
      `--by-on-accent`, `--by-success-green`, `--by-success-dark-bg`, `--by-success-dark-text`,
      `--by-warning-bg`, `--by-warning-text`, `--by-warning-accent`, `--by-tier-discount`,
      `--by-error-dark-bg/-text/-border`.
    Converting a token before its utility exists would produce a class name Tailwind never
    generates — a silent-failure mode in the same family as the 6.3a link-chain bug. **Extend
    the config first (6.3b-1), convert second.**
  - **Pre-existing config bug found, not fixed here**: the config maps
    `'by-night-on': 'var(--by-night-soft)'`, but `--by-night-soft` is `#1E1B17` (a near-black)
    while `--by-night-on` is `#C9BFA8` (the light on-night text color). Any existing
    `text-by-night-on` therefore renders near-black on near-black. Left alone deliberately —
    changing it is a visual change to whatever currently uses it, which belongs in its own
    microstep with its own browser check, not folded into a mechanical conversion pass.
  - **The open risk this split was designed to surface early**: the CDN injects its generated
    stylesheet at runtime, and admin.html has its own `<style>` block (58–459) defining `.by-*`
    component classes. An inline `style=` beats both; a Tailwind class does not. Where a
    converted element also carries a `.by-*` class touching the same property, the winner is
    decided by injection order, not specificity. 6.3b-1 was deliberately small so this could be
    proven or disproven in the browser before ~500 further conversions depended on it.
  - **RESOLVED 2026-07-31 — Tailwind wins. 6.3b-2..6 are cleared to proceed.** User visually
    verified `bigyes.lvh.me:5004/dashboard` after 6.3b-1. The decisive test case was the header
    avatar: the page's own `.av` rule sets `width:32px;height:32px`, and 6.3b-1 replaced the
    inline 28px override with Tailwind's `w-7 h-7`. The avatar rendered at 28px, i.e. the
    Tailwind utility beat the `.by-*`/`.av` component class at equal specificity — consistent
    with the Play CDN appending its generated `<style>` to `<head>` after the page's own.
    Also confirmed correct in the same pass: user-menu dropdown position + hard shadow, the
    "Add performer" button (1.5px border, uppercase, hard shadow), and the mobile drawer.
    **Consequence**: converting `style=` → Tailwind utility is safe in this file even when the
    element also carries a `.by-*` class. This does NOT extend to `!important` rules (e.g.
    `#user-menu-drop button:hover` at line ~414) or to ID-selector rules, which still outrank
    utilities on specificity regardless of order — check those individually if one is touched.

- [x] 6.3b-1 **DONE 2026-07-31 (Session 8), verified in browser.** Extended admin.html's inline
  `tailwind.config` with the 11 missing **color** tokens (list above — no borderColor/boxShadow/
  fontFamily additions were needed, see the correction above), then converted lines 463–622:
  flash messages, mobile top bar, mobile drawer, and the sticky header. `style=`-bearing lines in
  admin.html: 583 → 562. Jinja parse confirmed clean.
  - **Two inline styles deliberately survive in this range, both commented in-place:**
    1. `#header-av-img` / `#header-av-init` keep their `display` declaration inline.
       `_updateHeaderAvatar()` (line ~3131) reveals each node by assigning `style.display = ''`.
       A Tailwind `hidden` class would outlive that assignment and leave the element permanently
       hidden — a mechanical convert-everything pass breaks the avatar here. This is the
       generalisable lesson for 6.3b-2..6: **before converting a `display` declaration, grep for
       JS that assigns `.style.display` on that element.**
    2. `#header-av-init`'s per-user tint gradient (`linear-gradient(135deg,{{ tint[0] }},…)`) —
       computed per request, not a design token. Same documented exception as profile.html's.
  - **Boundary corrected from 463–806 to 463–622 (2026-07-31).** Lines 626–806 sit inside
    `{% if mock_preview %}` — a static design mockup that only renders with `?mock_preview=1`
    on the URL. Converting it in the pilot would mean the pilot's headline risk (CSS injection
    order) gets "verified" against markup the user isn't actually looking at on a normal
    `/dashboard` load. The mock block moves to 6.3b-2, where it is called out explicitly so
    whoever verifies it knows to append the query param.
  - **Verification (do not skip, Rule S6)**: user loads `bigyes.lvh.me:5004/dashboard` and
    confirms the header/drawer render identically. Specifically confirm a converted element that
    also carries a `.by-*` class still shows the intended color — that is the ordering test, and
    it is the whole reason this sub-microstep is small.
  - Commit: `phase(6.3b-1): extend admin.html tailwind config; convert header/drawer inline styles`

- [x] 6.3b-2 **DONE 2026-08-11, not yet browser-verified.** Converted lines 640–1113: the
  `mock_preview` block (roster table + volunteer-pool/scene-generator mock), the dashboard and
  performers-page headers, the Weekly Schedule Matrix, the live Roster section, the Shows &
  Volunteer Slots section (including the accepted/requested/unassigned shift-row states, which
  had a 3-way Jinja-conditional inline `background`/`border-color` — converted to a matching
  3-way conditional Tailwind class list rather than left inline, consistent with 6.3b-1's
  ordering-safety finding), and the Spontaneity Engine / Warm-up Draw section.
  - Boundary actually ends at line 1113 (`</section>` closing Spontaneity Engine, right before
    `{% endif %}` and the unrelated `bs-shows-bookings` backstage section begins) rather than the
    planned ~1105 — cut at the section edge per the plan's own instruction not to split mid-element.
  - `style=`-bearing lines in admin.html: 562 → 451 (~111 converted, slightly above the ~100
    estimate).
  - **`#roster-section`'s Jinja-only `display:none` (server-rendered once, not JS-toggled)
    converted to a conditional `hidden` class** — confirmed safe by grepping the whole file for
    `.style.display` assignments targeting `roster-section`; none exist (unlike the
    `#header-av-img`/`#header-av-init` case from 6.3b-1, which does have JS toggling it and was
    correctly left inline there).
  - **7 inline styles deliberately survive, each with a `WHY` comment in the markup:**
    `grid-template-columns` (layout, not a color token), `min-height:110px` (same), two
    `rgba(20,18,16,...)`/`rgba(255,255,255,.35)` translucent tints and one
    `rgba(193,122,32,.15)` tint with no registered Tailwind opacity utility for their underlying
    `--by-*` token, two per-performer avatar-tint `linear-gradient` values (same documented
    exception class as profile.html's), and one `font-size`/`padding` pair on `.chip-waiting`
    (layout, not color).
  - Jinja parse verified clean (`jinja2.Environment().parse()`) after the edit.
  - **Not yet committed or browser-verified** — see SESSION_STATE.md for commands. Verify the
    mock block with `?mock_preview=1` appended to the URL (only path that renders it), and verify
    the three shift-row states (accepted/requested/unassigned) on `/backstage/volunteer-shifts`
    or a dashboard with live shift data, since that conditional was restructured from an inline
    `style` ternary to a class ternary.
  - Commit: `phase(6.3b-2): convert admin.html mock-preview and roster/shows inline styles`

- [x] 6.3b-3 **DONE 2026-08-11, not yet browser-verified.** Converted the `shows_bookings`
  section (`#bs-shows-bookings`, lines 1114–1194: page header, KPI strip, filter pills, status
  bar, loading state) and the `scene_library` section (`#bs-scenelibrary`, lines 1197–1216:
  header, clear-all button, empty-state list) — both are `{% elif show_section == ... %}`
  branches, each rendered at its own `/backstage/...` URL, not the live `/dashboard`.
  - **Scope came out much smaller than the original ~1106–1560/243-line estimate**: only 25
    `style=` lines in these two sections combined (451 → 426). The 243-line figure for the
    1106–1981 range evidently included the `reports` section too (`{% elif show_section ==
    'reports' %}` starts immediately after scene_library, at what's now line 1218) — that
    section was never actually in scope for 6.3b-3's stated sections and is now 6.3b-4's entire
    remaining scope, not "the other half."
  - Standard conversions throughout (`border:var(--by-bd)` → `border border-by-ink`, filter-pill
    `border-radius:999px` → `rounded-full`, etc.) — no new patterns, no exceptions, no Jinja
    conditionals in the converted styles.
  - Jinja parse verified clean.
  - **CORRECTED 2026-08-11, after browser verification.** `#bs-shows-bookings` is confirmed
    live and correctly rendered at `bigyes.lvh.me:5004/backstage/shows` — `routes/bigyes.py`'s
    `backstage_shows()` renders `admin.html` with `show_section='shows_bookings'`, and the KPI
    strip/filter pills/sync buttons all render with the intended colors and hard shadows.
    **`#bs-scenelibrary`, however, is dead code.** `routes/bigyes.py`'s `backstage_scene_library()`
    (the actual handler for `/backstage/scene-library`) renders a **separate template,
    `scene_library.html`** — it never sets `show_section='scene_library'` or renders `admin.html`
    at all. The `{% elif show_section == 'scene_library' %}` branch inside `admin.html` has no
    route that can ever reach it. The conversion done above is harmless (no behavior change to
    anything live) but **unverifiable and currently unreachable** — not a completed, checked
    microstep in the sense Rule S6 intends. Flagged as a new open item — see 6.11 below. Do not
    delete the dead branch as part of this phase; that's a separate decision (dead-code removal
    vs. someday wiring it up), not a CSS conversion task.
  - Commit: `phase(6.3b-3): convert admin.html bookings/scene-library inline styles`

- [x] 6.3b-4 **DONE 2026-08-11, not yet browser-verified.** Converted the `reports` section
  (`#bs-reports`, lines 1211–1244: header + 4 export-report cards). This closes the
  `{% if show_section == 'shows_bookings' %}...{% elif ... %}...{% endif %}` chain that 6.3b-3
  started — all three backstage-section branches (`shows_bookings`, `scene_library`, `reports`)
  are now fully converted. 15 `style=` lines converted (426 → 411). No exceptions, no dynamic
  Jinja styles, no new patterns.
  - Jinja parse verified clean.
  - **CORRECTED 2026-08-11, after browser verification: `#bs-reports` is also dead code**, same
    pattern as `#bs-scenelibrary` in 6.3b-3 above. `routes/finance.py`'s `backstage_reports()`
    renders a separate template, `reports.html` — not `admin.html`, and never sets
    `show_section='reports'`. The `{% elif show_section == 'reports' %}` branch is unreachable.
    Conversion done, harmless, but unverifiable. `reports.html` (the real, live template) is
    already 6.3e scope (94 `style=` occurrences) — this doesn't change that plan, it just means
    today's `#bs-reports` work inside `admin.html` isn't the thing that actually needs it.
  - Commit: `phase(6.3b-4): convert admin.html reports-section inline styles`

- [x] 6.3b-5 **DONE 2026-08-11, not yet browser-verified. Redefined from the original estimate**
  after finding the actual file structure doesn't match it: modal markup isn't a clean
  1982–4611 block — the first `<script>` tag starts at line ~1982 itself, and 7 of admin.html's
  modals (`modal-add-person`, `modal-add-class`, `modal-add-show`, `modal-assign-volunteer`,
  `modal-student-info`, `modal-bulk-upload`, `modal-my-config`) sit **before** 1982, immediately
  after `</main>`, interleaved with nothing but the page footer. Converted that actual
  contiguous block instead: the footer (copyright/privacy link) plus all 7 of those modals,
  lines ~1246–1981 — a clean cut ending right at the first `<script>` tag. `style=`-bearing
  lines: 411 → 219 (192 converted). The remaining modals (`modal-show-fin`, `modal-edit-show`,
  `modal-delete-show`, `modal-delete-all-shows`, `modal-spont-pool`, `modal-send-mail`,
  `modal-improv-warn`) are physically interleaved with `<script>` blocks further down
  (~4200–4900+) and were **not** touched — see new 6.3b-5b below.
  - **New discipline established this microstep, generalizing 6.3b-1's header-avatar caution
    beyond `display`**: before converting any inline style whose element has an `id`, grepped
    the whole file for `document.getElementById('that-id')` (or the element's class, for
    repeated elements like `.cfg-char-btn`/`.sp-role-btn`) to check what JS does to it. Two
    outcomes:
    1. **JS always assigns an explicit value on every branch, never clears to `''`** — safe to
       convert to a static-or-Jinja-conditional class for the default render state, since JS
       unconditionally overwrites via inline style on interaction regardless of what class is
       present. Confirmed and converted under this reasoning: `#spill-*`/`#volOnly-pill` filter
       pills (6.3b-2, retroactively confirmed safe), `#sys-role-btn-*`, `#new-person-fin-track`/
       `-thumb`, `#sp-active-track`/`-thumb`, `.cfg-char-btn` (border-color/background — all of
       `cfgPickCharacter()`/`cfgHandleUpload()`/`cfgPickTint()`/`openMyConfig()` always set
       concrete values). `.sp-role-btn`'s active state turned out to be CSS-class-driven already
       (`.sp-role-btn.active` in the `<style>` block, not JS inline styles) — no JS risk at all.
    2. **JS clears to `''` (falls back to CSS cascade) on at least one branch** — inline style
       must stay, exactly like the header avatar. Found and kept inline, each with a `WHY`
       comment: `#past-term-warning`'s `display` (`_resetClassModal()` sets literal `'none'`,
       nothing re-shows it via class, kept for consistency with the pattern);
       `#roster-selected-summary`'s `display` (`toggleRosterStudent()` sets `''`/`'none'` by
       selection count — a real find, would have broken silently, this is the same failure class
       as the header avatar bug, just in a modal instead of the header); `#cfg-av-img`/
       `#cfg-av-init`'s `display` (`_updateCfgPreview()`, same pattern as
       `_updateHeaderAvatar()` — also a real find, this is the **My Config avatar preview**,
       adjacent to the already-known 6.10 avatar bug, so extra caution paid off here
       specifically).
  - Jinja parse verified clean after each modal.
  - **Verify**: open each modal from `bigyes.lvh.me:5004/dashboard` or `/performers` (Add
    Performer, Add Class, Add Show, Assign Volunteer via a shift, click a roster row for Student
    Info, Import Excel, the Config gear). Specifically exercise the two real finds above — toggle
    enrollment checkboxes in Add Class until the "N selected" summary should appear/disappear,
    and switch avatar mode in Config (character → gradient → upload) to confirm the preview
    image/initials never get stuck.
  - Commit: `phase(6.3b-5): convert admin.html footer and first 7 modals' inline styles`

- [x] 6.3b-5b **DONE 2026-08-11, not yet committed/browser-verified.** Converted the remaining
  modals: `modal-show-fin`, `modal-edit-show`, `modal-delete-show`, `modal-delete-all-shows`,
  `modal-spont-pool`, `modal-send-mail`, the global `#by-confirm-modal`, `#bulk-fab`, and
  `modal-improv-warn`. `style=`-bearing lines: 183 → 99 (84 converted).
  - **Milestone: this closes out all non-script markup in admin.html.** A follow-up check
    (counting `style="` occurrences that fall outside every `<script>...</script>` region)
    found only 35 remaining outside scripts, and all 35 are already-justified exceptions:
    every modal's `rgba(20,18,16,.5)` scrim overlay (never mapped to a token — translucent
    black, no matching utility), the header/config avatar tint gradients and display toggles
    (6.3b-1/6.3b-5 exceptions), the weekly-matrix grid/min-height layout properties (6.3b-2),
    two `3px 3px 0 0 var(--by-ink)` shadows that don't match the 4px `shadow-by-hard` token
    (modal-show-fin's tier/fee Add buttons), and one **new, real find**: `by-confirm-modal`'s
    "BigYes · Confirm" label used `color:var(--by-night-on)` — converting it to the
    `text-by-night-on` utility would have hit the **already-documented, not-yet-fixed Tailwind
    config bug** (`'by-night-on': 'var(--by-night-soft)'` — wrong token, near-black instead of
    light — see the 2026-07-21 note under "Current Status" in SESSION_STATE.md). Left inline,
    referencing the CSS var directly, to bypass the broken utility rather than ship invisible
    text. The remaining 64 `style=` occurrences are all inside `<script>` blocks — 6.3b-6 scope.
  - **New pattern this pass**: `#by-confirm-modal`'s Cancel button couples an inline
    `background:var(--by-bg)`-turned-class with an `onmouseover`/`onmouseout` pair that sets
    `this.style.background` explicitly on both hover and leave (never clears to `''`) — same
    safe "always-explicit" category as everything else, converted normally, hover JS left
    untouched (didn't attempt to also replace it with a `hover:` utility — that changes the
    interaction mechanism, not just the color source, and is out of scope for a style-property
    conversion pass).
  - Jinja parse verified clean after each modal.
  - Commit: `phase(6.3b-5b): convert admin.html remaining modal inline styles`

- [x] 6.3b-6 Convert inline styles inside JS-generated HTML strings. **Done 2026-08-11.**
  Surveyed all 64 `style=` occurrences inside `<script>` blocks (19 line clusters, matching the
  original ~2119–3873/3921–4222/4612–5075 estimate) before touching anything, and split them by
  whether the value is a fixed/static token or a genuinely runtime-computed value:
  - **Converted (static tokens, ~53 of 64)**: roster row/card renderer (`rowHTML`, `cardHTML` —
    inactive-state dimming, the inactive badge, vol-toggle button, status chip sizing), the
    volunteer-pool list, `openStudentPanel`'s badges/enrolled-classes list/big avatar `<img>`,
    the `updateRole` success-handler badge duplicate, the cast picker in Add Show, the roster
    search list in Add Class (kept the `onmouseover`/`onmouseout` hover-background JS untouched,
    same "don't change the interaction mechanism" rule as 6.3b-5b), the bulk-upload result/error
    banners, the "recently added" list item in Add Person, the show-finance ticket-tier and fee
    list renderers (including converting the `tier_type → CSS var` badge-color lookup table to a
    `tier_type → Tailwind class` lookup — safe because it's a closed 4-value enum, not an
    arbitrary runtime value), and the undo-batch toast (`_renderContainer` — fully static, the
    single largest block at ~30 style properties).
  - **Left inline (genuinely dynamic, 11 of 64)**: every avatar `background:` using a per-user
    `linear-gradient(...)` tint pair, and the level-bar's `width:${pct}%`. Same exception family
    as the avatar-tint spots already documented in 6.3b-1..5b. Where a dynamic-bg element also
    had static sibling properties (e.g. `width:36px;height:36px;flex-shrink:0` alongside
    `background:${tint}`), split the two apart: static parts moved to classes (`w-9 h-9
    flex-shrink-0`), only `style="background:${tint}"` stays inline.
  - **Real bug caught by testing, fixed before commit**: first pass converted the inactive-row
    dimmer to a class named `opacity-45`, mirroring the original `opacity:0.45` inline value —
    but Tailwind's default opacity scale doesn't include 45 as a stop, so `opacity-45` silently
    generates no rule at all (classic silent-failure risk flagged for this whole microstep).
    Caught by injecting the class live via `javascript_tool` and reading `getComputedStyle`
    (`opacity` came back `"1"`, not `0.45`) — fixed to the arbitrary-value form
    `opacity-[.45]`, then re-verified the same way (`0.45` confirmed, with Tailwind's CDN JIT
    given a ~300ms settle delay — reading `getComputedStyle` immediately after adding a class
    can race the CDN's MutationObserver and falsely look broken; always allow a brief wait).
  - **Real shadow-value catch**: the undo-batch toast's box-shadow is `3px 3px 0 0 var(--by-ink)`
    — 1px smaller than the `shadow-by-hard` utility (`4px 4px 0 0`) already used everywhere else
    in the file. Used the arbitrary-value form `shadow-[3px_3px_0_0_var(--by-ink)]` instead of
    reaching for the existing utility, avoiding a silent 3px→4px regression (same "shadow
    mismatch" exception family already noted in 6.3b-5b).
  - **Real pre-existing bug found, NOT caused by this conversion, NOT fixed here**: added a real
    test ticket tier via the live "Money Things" drawer to verify the tier-badge color-lookup
    conversion. The row rendered as `undefined × €NaN = €0.00` with the badge always falling
    back to its gray default color. Root cause: `/api/show/<id>/ticket-tiers/add` returns
    `{capacity, id, label, price, sold}`, but `renderSfinTiers()` reads `t.quantity`,
    `t.unit_price`, and `t.tier_type` — none of which exist on the response. This field-name
    mismatch is identical for the pre-existing inline-style code and the converted Tailwind
    code (verified by reading the untouched interpolation logic — I only changed the
    surrounding `style=`/`class=`, never the `${t.quantity}`/`${t.unit_price}` expressions
    themselves), so it is not a regression from this pass. Test tier deleted afterward, no
    lasting data change. Logged here as a new finding for the project owner; not in scope to
    fix as part of a CSS conversion microstep.
  - Verified live via `bigyes.lvh.me:5004`: Performers page (roster dimming/sizing, bulk-select,
    student panel), Add Class modal (roster search + hover), Add Show modal (cast picker),
    Money Things drawer (tier add/delete), and the undo-batch toast (verified via direct DOM
    injection of the exact converted template output, since triggering it for real requires an
    actual destructive delete which wasn't appropriate against seed data).
  - `style=` count inside `<script>` blocks: 64 → 11 (all 11 are the documented dynamic
    exceptions above). Jinja parse verified clean throughout.
  - Commit: `phase(6.3b-6): convert admin.html JS-generated inline styles`

## PHASE 6 CLOSURE PLAN — rewritten 2026-08-19 in response to user feedback that Phase 6
## has run far longer than scoped (started 2026-07-16; over a month vs. Phases 1-5's ~10 days
## combined). 6.3c/6.3d/6.3e below were three vague line items covering 1,051 total inline
## styles across 8 files with no real breakdown — that vagueness is part of why progress felt
## invisible. Broken into concrete numbered sub-microsteps below, sized against admin.html's
## actual observed rate (595 style= occurrences → 7 sub-microsteps, 6.3b-1 through 6.3b-6/5b,
## ~85 conversions/substep average). Substep counts below are a PLANNING ESTIMATE based on that
## one data point — actual pace may differ once a file's real structure (how much is static
## Jinja markup vs. JS-generated HTML strings, like admin.html's 6.3b-6) is known. Verify by
## checking off substeps as they land rather than trusting the estimate going in.
##
## Remaining `style=` counts, verified by grep 2026-08-19 (deterministic, not an estimate):
## classes.html 330, ensemble_room.html 237, profile.html 142, callboard.html 102,
## reports.html 94, comms.html 59, finances.html 51, activity_log.html 30, scene_library.html 6.
## Total: 1,051.

- [x] 6.3c Replace inline `style=` attributes in classes.html. (330 occurrences — largest
  remaining file, similar scale to admin.html's 595.)
  **DONE 2026-09-07 (Cowork session): 6.3c-1 through 6.3c-verify all complete, browser-verified
  against the user's live server, full test suite green (89/89). 330 -> 17 remaining `style=`
  occurrences, all documented exceptions (dynamic values or JS-touched toggles) — see
  6.3c-JS/6.3c-verify entries below for full detail.**
  - [x] 6.3c-1 **DONE 2026-08-19 (Session 10), browser-verified.** Converted the mobile top
    bar, sticky header (sync/add-class/add-show/add-performer buttons, user-menu button +
    dropdown), page title, and KPI strip — lines 403-583, 31 of 32 `style=` attributes in that
    block. Extended the local Tailwind config with the missing `by-*` color tokens the file
    needed but never exposed as utilities (`by-on-accent`, `by-success-green`,
    `by-future-purple`, `by-warning-*`, `by-alert-bg`) plus a `boxShadow.by-hard`/`by-hard-yes`
    pair — same fix admin.html needed in 6.3b-1.
    - The 1 surviving inline style is `#header-av-img`/`#header-av-init`'s `display`/size/border
      block, kept inline on purpose: `_updateHeaderAvatar()` sets `.style.display` directly, so
      a Tailwind `hidden` class would outlive that JS write — identical exception to admin.html's
      6.3b-1.
    - Browser-verified live against `bigyes.lvh.me:5004/classes`: header, KPI cards, and the
      user-menu dropdown (position, border, hard-shadow) all render correctly; network tab shows
      all 5 CSS files still 200; no console errors.
    - Commit: `phase(6.3c-1): convert classes.html header/nav/KPI-strip inline styles`
  - [x] 6.3c-2 **DONE 2026-08-26 (Session 11), browser-verified.** Converted the "STUDIO
    CALENDAR" section (week/month nav header, the month-grid and week-grid calendar itself, and
    the Today/Class-session legend) — lines 598-769 of the pre-edit file, all 40 `style=`
    attributes in that block (`grep -c` line-count 300 -> 260; the file-wide substring count
    dropped by exactly 40 too, confirming nothing was missed). No new Tailwind config tokens
    needed — all colors/borders were already exposed by 6.3c-1's config additions.
    New conversion patterns established for later substeps: `grid-cols-[repeat(7,1fr)]` for
    `grid-template-columns:repeat(7,1fr)`; `border-b-[1.5px] border-by-ink` for
    `border-bottom:var(--by-bd-thick)`; and moving a `{% if %}...{% else %}...{% endif %}`
    conditional directly into `class=` (each branch its own utility/color class) to replace the
    same conditional previously built inside `style=` — used for the today-highlight, the
    non-current-month dimming, and the today/non-today text-color swaps.
    - Applied via a regex-substitution script run against the live file: each of the 34 rules
      asserted its expected match count (1 or 2) before writing anything, so a miscount would
      have aborted with zero changes rather than silently corrupting the file.
    - JS-touch-grep: no `id` attributes in this block — nothing for `getElementById`/
      `querySelector` to touch. Confirmed clean.
    - Jinja parse check: passed.
    - Browser-verified live against `bigyes.lvh.me:5004/classes` (week view) and `?view=month`
      (month view): nav buttons, calendar grid, today highlight in both views, non-current-month
      dimming, and the legend swatches all render correctly; all 5 vessel CSS files still 200;
      no new console errors (only the pre-existing, unrelated Tailwind-CDN production-use
      warning). Mobile-viewport check via `resize_window` was inconclusive — the screenshot tool
      kept returning the desktop layout regardless of window size, a browser-tool quirk, not a
      code issue — worth a manual mobile check next time the user is at their own browser.
    - Commit: `phase(6.3c-2): convert classes.html calendar section inline styles`
  - [x] 6.3c-3 **DONE 2026-08-26 (Session 11, continued), browser-verified.** Converted the
    "TERM BOUNDARY MANAGER" section (the collapsible "Season Acts & Curtain Calls" panel, its
    4 term cards with active/past/upcoming status dots and labels, the start/end date inputs,
    and the per-term save-status message) — lines 767-821 of the pre-6.3c-3 file, all 9
    `style=` attributes in that block. `grep -c 'style='`: 260 -> 251.
    - Two elements needed a JS-touch check before converting (both cleared): `#term-section`'s
      `max-height` is always set directly by `toggleCollapse()` on every open/close, so the
      inline write permanently overrides whatever the class says once the user interacts —
      converting the initial `999px` to `max-h-[999px]` is safe. Same reasoning for
      `#term-status-{{ term.id }}`'s color: `saveTerm()` always sets `statusEl.style.color`
      explicitly on both its success and error paths, so the class default
      (`text-by-ink-3`) is only ever visible pre-interaction.
    - The two conditional-color spans (status dot, Active/Past/Upcoming label) moved their
      `{% if is_active %}...{% elif is_past %}...{% else %}...{% endif %}` from inside `style=`
      directly into `class=`, same pattern as 6.3c-2.
    - Browser-verified live against `bigyes.lvh.me:5004/classes`: all 4 term cards render with
      correct status dot/label colors (grey "Past" x3, gold "Active" x1), date inputs keep their
      bordered/mono styling, and clicking the section's collapse toggle still closes and
      re-opens it correctly (confirms `toggleCollapse()`'s direct `style.maxHeight` writes still
      work against the new `max-h-[999px]` class default) — no console errors. Did not click any
      "Lock It In!" save button, to avoid submitting an unintended date change to real data.
    - Commit: `phase(6.3c-3): convert classes.html term-boundary-manager section inline styles`
  - [x] 6.3c-4 **DONE 2026-08-26 (Session 11, continued further), browser-verified.**
    Converted the "THE TROUPE'S WORKSHOPS" section in full: the section header, the sync
    button, the 3 filter pills (with their status dots), the "Full Ensemble" pill, all 3
    class-group headers (On Stage/Warming Up/Curtain Down — background, border, shadow, the
    colored left accent bar), all 3 repeated class-card blocks (title, status chip, fee tag,
    schedule/teacher line, left accent bar, hover transition, enrollment numeral, chevron
    icon), and the empty-state message — lines 819-1024 of the pre-6.3c-4 file. 49 of the 54
    `style=` attributes in that block converted (38 substitution rules, several matching more
    than one nearly-identical occurrence across the active/future/past blocks).
    `grep -c 'style='`: 251 -> 202.
    - **5 intentional exceptions, left inline, same category as the header-avatar exception
      from 6.10/6.3c-1**: the future- and past-status class-cards' `style="display:none;"` /
      `style="display:none;opacity:.65;"` — `applyClassFilter()` sets `card.style.display`
      directly on every filter click, including setting it back to `''` (empty) to reveal a
      card, which only works if nothing else is holding `display:none` via a permanent CSS
      class; converting these to a `hidden` Tailwind class would have permanently pinned them
      hidden regardless of filter, since JS never removes classes here, only clears the inline
      style. Verified by re-testing every filter pill live (see below). The 3
      `enrollment-meter-fill` divs' `style="width:{{ bar_pct }}%;"` were also left inline — a
      genuinely continuous per-class server-computed value, not a fixed design token, same
      category as admin.html's per-user avatar-tint gradients (6.3b's documented exception).
    - **Caught and fixed a self-inflicted bug before verification**: the first pass of the
      conversion script wrote the 3 class-group headers' new utility classes as a *second*,
      separate attribute after `class="...">` had already closed (multi-line `class="..."`
      then `style="...">` source layout — the regex matched only the `style=` part and
      dropped the replacement in its place instead of merging it back into the `class=` value),
      producing invalid HTML like `class="...px-4 py-2.5" bg-by-yes border-[1.5px] ...">`.
      Caught by diffing against the pre-edit backup before running any further checks; fixed
      with a follow-up script that matched the full two-line `class="..."` / `style="...">`
      span and replaced it with one correctly-merged `class="...">`. Lesson for future
      substeps: a multi-line `class="A"` then `style="B">` source needs the regex to span
      *and replace* both attributes together, not just swap out the `style=` piece in isolation.
    - JS-touch-grep and reasoning documented above for the 2 `display:none` exceptions;
      `enrollment-meter-fill` and `enrollment-meter-top`/`.term-status-dot` conditional colors
      confirmed not JS-touched (server-rendered Jinja conditionals only).
    - Jinja parse check: passed.
    - Browser-verified live against `bigyes.lvh.me:5004/classes`: full "On Stage" default view
      renders correctly (chips, fee tags, schedule/teacher text, enrollment bars, chevrons, left
      accent bars, sync button, filter pills with colored dots). Clicked through all 4 filter
      pills (On Stage -> Warming Up -> Full Ensemble -> back to On Stage) to specifically
      exercise the `display:none` exception path: Warming Up (0 matches) correctly hid every
      card with no group headers shown; Full Ensemble correctly showed all 3 group headers
      (On Stage gold, Warming Up purple-accented, Curtain Down grey/85%-opacity) with their
      counts and all class cards, confirming `applyClassFilter()` still works exactly as before
      against the mix of new Tailwind classes and the untouched inline `display:none`. No
      console errors.
    - Commit: `phase(6.3c-4): convert classes.html "Troupe's Workshops" section inline styles`
  - [ ] 6.3c-5 (the remaining `style=` occurrences past line 1024 — six named modals, taken
    one at a time as separate microsteps: `class-panel`, `delete-confirm-panel`,
    `modal-add-person`, `modal-add-class`, `modal-add-show`, `modal-my-config`). Same
    discipline as 6.3c-1 through 6.3c-4: JS-touch-grep before converting (modals are
    opened/closed via JS, so check for direct `.style.display`/`.style.X` writes the same
    way `applyClassFilter()` was checked in 6.3c-4), Jinja parse check, diff-against-backup
    before other checks, browser-verify each modal's actual open/close/submit interactions
    before calling it done. `<script>`-generated inline styles inside these modals' JS
    (e.g. `renderCfinFees()`'s templated `<li>` strings) are OUT of scope here — they belong
    to 6.3c-JS below, not this substep.
    - [x] 6.3c-5-1 **DONE 2026-08-26 (Session 11, continued further), browser-verified.**
      Converted the page footer (3 `style=` attributes, just before the modals begin) and
      the full "Class detail panel" (`#class-panel`) modal: overlay, panel-inner wrapper,
      header (title, close button), Cast/Finances tab bar, teacher section (select, Assign
      button), capacity section (percent, meter fill, summary, input, Save button, status
      message), add-to-cast section (search icon/input, empty-state message), the Finances
      tab's revenue calculator, expense line items, and the panel footer — lines 1024-1211
      of the pre-edit file. 44 of the 45 `style=` attributes in that block converted (44
      substitution rules, applied cleanly on the first attempt — no mismatches, no
      merge-corruption on retry this time). `grep -c 'style='`: 202 -> 158.
      - **1 intentional exception, split rather than left whole**: `cp-enroll-empty`'s
        `style="display:none;color:var(--by-ink-4);"` — `_renderCpEnrollList()` sets
        `emptyEl.style.display` directly to `''` or `'none'` to reveal/hide the "No members
        to add" message, the same pattern as 6.3c-4's `display:none` exceptions. Rather than
        leaving the whole attribute inline (as 6.3c-4 did, since those cases had no other
        convertible property), split it: kept `style="display:none;"` inline (JS-protected)
        and moved the unrelated `color` into a `text-by-ink-4` class, since JS never touches
        color on this element. This is a refinement of the JS-touch discipline: never leave
        a JS-safe property inline just because it's bundled with an unsafe one.
      - JS-touch-grep covered: `switchCpTab()` always sets `.style.color` and
        `.style.borderBottomColor` on both tab buttons on every call (never clears to a
        default) — safe to convert their full styles, including the active-state
        color/border, since JS's direct writes still override Tailwind classes. Likewise
        `cp-capacity-fill`'s width, `cp-capacity-summary`'s color, `cp-capacity-status`'s
        color, `cfin-gross`'s color, and `cfin-net`'s color are all always set to a concrete
        value by `_renderPanelCapacity()`/`saveClassCapacity()`/`calcClassNet()` on every
        call — safe to convert their template-default styles. `cfin-enrolled`,
        `cfin-fees-total`, and `cfin-fee-status` are only touched via `.textContent` /
        `.classList`, never `.style` — fully safe.
      - Jinja parse check: passed. Defensive whole-file scan (same heuristic as 6.3c-4's
        bug-catch, checking for a closed attribute-quote line followed by a bare-token line)
        found zero suspects this time.
      - Browser-verified live against `bigyes.lvh.me:5004/classes`: opened the class detail
        panel from a class card — header, tab bar, teacher/capacity sections, and student
        roster all render correctly (Assign/Save buttons show the correct hard-shadow
        styling). Clicked the Finances tab to specifically exercise `switchCpTab()`'s direct
        style writes: active/inactive tab coloring swapped correctly, revenue calculator
        rendered with correct figures and colors. Typed a non-matching search query in the
        "Add Student" field to specifically exercise the `cp-enroll-empty` split-style
        exception: the "No members to add" message correctly appeared, then correctly
        disappeared again when the query was cleared. No console errors on fresh page load
        or after these interactions.
      - Commit: `phase(6.3c-5-1): convert classes.html footer and class-detail-panel modal
        inline styles`
    - [x] 6.3c-5-2 **DONE 2026-08-26 (Session 11, continued further), browser-verified.**
      Converted the `delete-confirm-panel` modal in full: overlay, panel-inner wrapper,
      warning header (eyebrow + title), body paragraph, the permanent-deletion warning box,
      the footer, and the "strike the set" confirm button — all 9 `style=` attributes in
      that block. `grep -c 'style='`: 158 -> 149.
      - **Re-verified the flagged boundary concern before scoping**: the earlier rough
        per-marker scan measured `delete-confirm-panel` to `modal-add-person` as 694 lines
        and warned this likely wasn't all modal content. Confirmed correct: the actual
        modal markup is only lines 1207-1226 (20 lines, 9 `style=` attributes); everything
        from line ~1228 to ~1901 is a single `<script>` block containing every shared JS
        function for the page (already read/documented in earlier substeps —
        `openClassPanel`, `closeClassPanel`, `switchCpTab`, `deleteClassFromPanel`,
        `cancelDeletePanel`, `confirmDeleteClass`, etc.) before `modal-add-person` begins.
        This means 6.3c-5's per-modal size estimates from that same rough scan were
        measuring modal-to-modal distance, not modal size, for every modal after the first
        — a scoping detail worth remembering for 6.3c-5-3 through 6.3c-5-6 too.
      - JS-touch-grep: `deleteClassFromPanel()`, `cancelDeletePanel()`, and
        `confirmDeleteClass()` (already read during 6.3c-5-1's JS survey) only touch this
        modal's elements via `.textContent` (`dcp-title`, `dcp-body`) and `.classList`
        (`delete-confirm-panel` itself, via the `hidden`/`open` classes) — no `.style`
        writes anywhere in this modal's open/close/confirm path. Every `style=` attribute
        in this block was therefore fully convertible, no split-style exceptions needed.
      - Jinja parse check: passed. Diff against pre-edit backup and the defensive
        whole-file scan (same heuristic as 6.3c-4/6.3c-5-1) both came back clean — no
        merge-corruption.
      - Browser-verified live against `bigyes.lvh.me:5004/classes`: opened a class's detail
        panel, clicked "Cut from the Show" to trigger `deleteClassFromPanel()` — the
        confirmation panel slid in correctly with the warning header (tomato text on
        alert-bg background, tomato left border), the populated title/body text, the
        permanent-warning box, and both buttons all rendering correctly. Clicked
        "No wait, keep them!" (never "Yes, strike the set", to avoid deleting real data)
        and confirmed `cancelDeletePanel()` still closes the panel correctly, returning to
        the class detail panel underneath. No console errors.
      - Commit: `phase(6.3c-5-2): convert classes.html delete-confirmation-panel modal
        inline styles`
    - [x] 6.3c-5-3 **DONE 2026-08-26 (Session 11, continued further), browser-verified.**
      Converted the `modal-add-person` modal in full: overlay, panel-inner wrapper, header
      (title, subtitle, close button), Full Name / Email inputs, Role Type label, the two
      Access Level toggle buttons (Student/Teacher), the subrole helper note, and the
      footer (Cancel button) — all 19 `style=` attributes in that block. `grep -c 'style='`:
      149 -> 130.
      - **Re-measured the modal's actual span first**, per the 6.3c-5-2 lesson: confirmed
        via `awk`/`grep` that lines 1900-1987 (before `modal-add-class` begins) contain no
        embedded `<script>` block, so unlike `delete-confirm-panel` this modal's original
        rough estimate was accurate — the full span is genuine modal markup.
      - JS-touch-grep: `openModal()`/`closeModal()` only touch `classList` (`hidden`/
        `open`), never `.style`, on the modal and its overlay/panel — safe to convert.
        `selectSystemRole()` always sets `.style.background` and `.style.color` to a
        concrete value on both `sys-role-btn-student` and `sys-role-btn-teacher` on every
        call (never clears to empty) — same pattern as 6.3c-5-1's tab buttons — so their
        full default styles (including the active-state background/color) were safely
        converted to Tailwind classes. `showFeedback()` (used by `createPerson()` for
        `add-person-status`) only ever sets `.className`/`.textContent`, never `.style`,
        and that element has no `style=` attribute in the markup regardless. No split-style
        exceptions were needed this substep.
      - Jinja parse check: passed. Diff against the pre-edit backup and the defensive
        whole-file scan (same heuristic as prior substeps) both came back clean — no
        merge-corruption. Two substitution rules needed to include extra surrounding
        context (the header block and the footer block, and the overlay+panel-inner pair)
        to stay unique, since `modal-add-class`'s markup shares several identical
        `style=` strings.
      - Browser-verified live against `bigyes.lvh.me:5004/classes`: clicked "Add
        Performer" to open the modal — header, Full Name/Email inputs, Role Type cards,
        and Access Level buttons all render correctly (Student active by default, gold
        background). Typed into the Email field, clicked "Teacher" to specifically
        exercise `selectSystemRole()`'s direct style writes: Teacher correctly turned gold
        and Student correctly reverted to white, confirming the JS still overrides the
        converted classes. Clicked "Cancel" (never "Add Person", to avoid creating a real
        person record) and confirmed the modal closed cleanly. No console errors.
      - Commit: `phase(6.3c-5-3): convert classes.html modal-add-person inline styles`
    - [x] 6.3c-5-4 **DONE 2026-08-26 (Session 11, continued further), browser-verified.**
      Converted the `modal-add-class` modal in full: overlay, panel-inner wrapper, header,
      Class Name / Day / Time / Select Term / Assign Teacher fields, the past-term-warning
      box, the Initial Enrollment roster search (icon, input, results list, selected-count
      summary), the "Tip" note, Maximum Students / Tuition Fee fields with their optional
      sub-labels, and the footer — 33 of 33 `style=` attributes in that block (35 raw
      `style=` occurrences, since two lines each carried a label plus an inline `(optional)`
      span). `grep -c 'style='`: 130 -> 99.
      - **Re-measured the modal's actual span first**, per the 6.3c-5-2 lesson: confirmed
        via `awk` that lines 1985-2096 (before `modal-add-show` begins) contain no embedded
        `<script>` block, so this modal's original rough estimate was accurate.
      - **2 split-style exceptions**, same discipline as 6.3c-5-1's `cp-enroll-empty`:
        `#past-term-warning`'s `display:none` stays inline — `handleTermChange()`,
        `confirmPastTerm()`, `resetTermSelect()`, `_resetClassModal()`, and `createClass()`
        all set `.style.display` directly to a concrete value — but its `background`,
        `border`, and `padding` were never JS-touched and were converted to classes.
        Likewise `#roster-selected-summary`'s `display:none` stays inline
        (`toggleRosterStudent()`/`_resetClassModal()` set it directly) while its `color`
        and `font-family` were converted. `#roster-search-list` (JS only ever sets
        `.innerHTML`, never `.style`) and the clock-emoji span / warning-body paragraph
        (never JS-touched) were all fully converted with no exceptions.
      - Jinja parse check: passed. Diff against the pre-edit backup and the defensive
        whole-file scan both came back clean — no merge-corruption. The clock emoji
        (`🕰️`) was matched by splitting its rule so the multi-codepoint glyph itself never
        had to be retyped in the substitution script — only the surrounding tag text was
        matched, with the emoji left completely untouched in place.
      - Browser-verified live against `bigyes.lvh.me:5004/classes`: opened "Add Class" —
        all fields, the select-term dropdown, and the Initial Enrollment search box (icon,
        input, "No students found." result) rendered correctly. Selected a past term
        ("Winter 2026", ended) to specifically exercise `handleTermChange()`'s direct
        style write: the past-term-warning box appeared correctly (gold background, clock
        emoji, both buttons). Clicked "Pick another term" to exercise
        `resetTermSelect()`'s direct style write: the warning correctly disappeared and
        the term reset to "— No specific term —". Clicked "Cancel" (never "Add Class", to
        avoid creating a real class record) and confirmed the modal closed cleanly. No
        console errors.
      - Commit: `phase(6.3c-5-4): convert classes.html modal-add-class inline styles`
    - [x] 6.3c-5-5 **DONE 2026-08-26 (Session 11/12, continued), browser-verified.**
      Converted the `modal-add-show` modal in full (backdrop, panel-inner wrapper, header
      with title/subtitle/close button, Show Type select, Title field, Day/Time/Date/Ticket
      cost grid, Cast section, and the footer Cancel/Schedule Show buttons) — all 25 of 25
      `style=` attributes in that block, zero exceptions needed. `grep -c 'style='`: 99 -> 74.
      - **Re-measured the modal's actual span first**, per the 6.3c-5-2 lesson: confirmed via
        grep that lines 2096-2169 contain no embedded `<script>` block before `modal-my-config`
        begins.
      - JS-touch-grep on every `id`-bearing element in the block (`show-type-select`,
        `show-title-wrap`, `show-title`, `show-day`, `show-time`, `show-date`, `show-cost`,
        `cast-count`, `cast-list`, `add-show-status`, `show-type-hint`) found only
        `.value`/`.textContent`/`.classList`/`.required`/`.innerHTML` writes — no direct
        `.style.` mutation on any element that itself carried a `style=` attribute, so no
        split-style exceptions were needed here (unlike 6.3c-5-1/5-4). One indirect hit:
        `onShowTypeChange()` sets `titleWrap.style.display` on `#show-title-wrap`, but that
        div has no `style=`/inline styling of its own in the markup, so nothing to preserve.
      - **Confirmed the 6.3c-JS pattern is real, found while reading `initShowModal()`**:
        the cast-list roster rows are built via a JS template literal
        (`castList.innerHTML = CAST_PERFORMERS.map(p => ...)`) containing its own
        `style="background:var(--by-bg);" onmouseover="this.style.background=...">` markup —
        out of scope for this substep (HTML markup only), left for 6.3c-JS as planned.
      - Jinja parse check: passed.
      - Browser-verified live: opened "Add Show" — header, Show Type/Title/Day/Time/Date/
        Ticket-cost fields, Cast section, and Cancel/Schedule Show buttons all rendered
        correctly. Left Title empty and clicked "Schedule Show" to exercise the JS validation
        path — the `#add-show-status` message correctly un-hid ("Enter a title or select a
        show type."), confirming no record was created and the `hidden`-class toggle (separate
        from the style-attribute conversion) still works. Clicked Cancel — modal closed
        cleanly. All 5 CSS files still 200, no console errors.
      - Commit: `phase(6.3c-5-5): convert classes.html modal-add-show inline styles`
    - [x] 6.3c-5-6 **DONE 2026-09-07 (Cowork session), browser-verified.** Converted the
      `modal-my-config` panel in full: overlay, panel-inner wrapper, header, avatar section
      (label, wrapper div, character grid images/names, upload-photo label, gradient-colour
      label), name/bio fields (6 label+input/textarea pairs sharing one regex-driven pass),
      change-password section (wrapper, heading, 3 label+input pairs, Update button), and the
      footer (Cancel button). 30 of 33 `style=` attributes converted; `grep -c 'style='`:
      74 -> 44 file-wide.
      - **3 split-style exceptions, same discipline as 6.3c-5-1/5-4**: `#cfg-av-img`/
        `#cfg-av-init` keep their `display` toggle inline (`_updateCfgPreview()` sets
        `.style.display`/`.style.background` directly — identical pattern to the header-avatar
        and 6.3c-5-1 exceptions); the `.cfg-char-btn` template (Jinja-rendered per character,
        JS-touched via `.style.borderColor`/`.style.background` in `cfgPickCharacter()`/
        `cfgHandleUpload()`/`cfgPickTint()`/`openMyConfig()`) is left inline in full.
      - Jinja parse check: passed.
      - Commit: `phase(6.3c-5-6): convert classes.html modal-my-config inline styles`
  - [x] 6.3c-JS **DONE 2026-09-07 (Cowork session), browser-verified.** Confirmed the pattern
    is real (per 6.3c-5-5's finding) and swept every JS-generated inline style in the file, not
    just `initShowModal()`'s cast list: `_renderPanelRoster()`/`_renderCpEnrollList()` roster
    rows, `_renderPanelTeacher()`'s three display states, `renderCfinFees()`'s expense list,
    and `_renderRosterList()`'s student search results (Add Class modal) — plus one additional
    find beyond the six tracked modals, the global `#by-confirm-modal` (static HTML markup, not
    JS-generated, but never covered by any of the six-modal substeps — same category as
    admin.html's 6.3b-5b "new real find"). The cast-list's `onmouseover`/`onmouseout` pair was
    replaced with a `hover:bg-by-bg-2` utility instead of preserved as JS (unlike admin.html's
    6.3b-5b precedent) since it was a pure color-swap with no other logic — removes 2 inline
    handlers per row. `grep -c 'style='`: 44 -> 17.
    - **All 17 remaining `style=` occurrences in the file are documented, intentional
      exceptions**: header-avatar display toggle (6.3c-1), class-card filter `display:none`
      and enrollment-meter-fill `width:%` (6.3c-5-1), `cp-enroll-empty` display toggle
      (6.3c-5-1), 3x hardcoded two-color avatar gradients in JS templates (not design tokens,
      same category as the existing per-user tint exception), `past-term-warning`/
      `roster-selected-summary` display toggles (6.3c-5-4), and this session's `cfg-av-img`/
      `cfg-av-init`/`.cfg-char-btn`/tint-swatch-gradient exceptions above. Nothing left
      unconverted without a documented reason.
    - Jinja parse check: passed after every edit.
    - Commit: `phase(6.3c-JS): convert classes.html JS-generated inline styles + by-confirm-modal`
  - [x] 6.3c-verify **DONE 2026-09-07 (Cowork session).** Browser-verified live via Claude in
    Chrome against the user's actual running server (`bigyes.lvh.me:5004`, signed in as
    BigYes Admin): opened My Config (avatar preview swap character->gradient and back,
    character-grid selection highlight, password section) — all rendering and JS interactions
    correct; opened a class's detail panel Cast tab (populated roster rows, "no teacher
    assigned" state) and Finances tab (empty state, added and removed a real test expense to
    exercise the populated row template, revenue calc updated live); opened Add Class modal
    (form fields, Tip box, enrollment search empty state). Also loaded the Studio Dashboard to
    confirm no cross-page regressions. Zero console errors across all of it. Full automated
    suite also run same session: 89/89 passing (includes a live Flask test-client render of
    `/classes` itself, confirming the template is also server-side-render-clean, not just
    Jinja-parse-clean).
  - Commit per substep: `phase(6.3c-N): [section] — classes.html`
  - **Phase 6.3c is now closed.** `classes.html`: 330 -> 17 `style=` occurrences (all
    documented exceptions). Next: 6.3d (ensemble_room.html, 237 occurrences).

- [x] 6.3d Replace inline `style=` attributes in ensemble_room.html. **DONE 2026-09-07
  (Cowork session).** (243 occurrences by exact count, prior estimate of 237 was a rough
  pass — this file is structured very differently from admin.html/classes.html: instead of
  many separate modals, it's a single live-activity-feed page with one giant ~1200-line
  `<script>` block plus a second ~290-line `<script>` block for the class/responses modals.
  Scoped by line-range survey 2026-09-07 (Cowork session), occurrence counts per range
  verified by script, not estimated):**
  - [x] 6.3d-1 header/nav: toast, sidebar overlay, header greeting, search dropdown, user-menu
    dropdown — lines 264-455, 42 occurrences. 40/43 converted, 3 documented exceptions kept
    inline (toast opacity/transition — JS `.style.opacity` fade; avatar `display` toggle x2 —
    Jinja-conditional `.style.` pattern, no JS touch but kept for parity with the conditional
    markup shape).
  - [x] 6.3d-2 week-strip, activity-box, live-card sections — lines 456-620, 37 occurrences.
    35/36 converted (1 dead-code simplification along the way: a Jinja-conditional day-label
    color that was identical on both branches). 1 documented exception: `#actCategory` — JS
    fully overwrites `style.cssText` in `renderActivity()` via a `catColors` lookup, left as a
    full-element exception (same pattern as admin.html/classes.html precedent).
  - [x] 6.3d-2b (unplanned, found during 6.3d-JS cleanup): the KPI hero block (Active
    Classes / Total Students / Sessions This Week cards, "Ensemble Room" title) sits between
    6.3d-1's and 6.3d-2's line ranges and was missed by both substep boundaries in the
    original line-range survey — 9 occurrences, all static Jinja markup, fully converted with
    no exceptions needed.
  - [x] 6.3d-3 roster-panel section — lines 621-740, 22 occurrences. All 22 converted, zero
    exceptions (confirmed the `.style.display` JS touches on `#msgClassBtn`/`#detailsBtn`
    don't conflict since neither had a `display` property in its static markup).
  - [x] 6.3d-4 the three drawers (student-drawer, msg-drawer, month-drawer) — lines 741-848,
    13 occurrences. 12/13 converted, 1 documented exception: `#sd-av` — `openStudentDrawer()`
    sets `.style.background`/`.style.color` directly, so only its `border` was converted.
  - [x] 6.3d-5 classModal markup (HTML only, not its JS) — lines 2086-2217, 34 occurrences
    (33 after re-count with shifted lines). All converted except 6 documented exceptions, all
    single-property JS touches (`#classModal`/`#cmPanelStudents`/`#cmAddStudentBox`/
    `#cmPanelChallenge` `.style.display`; `#classModalPanel` `.style.transform`;
    `#cmChallengeStatus` `.style.color`). `#cmTabStudents`/`#cmTabChallenge`'s
    `.style.cssText +=` (append, not overwrite) was safe to convert in full since it only ever
    appends `background`/`color` — those two properties were simply left out of the class
    list rather than treated as a full-element exception.
  - [x] 6.3d-6 responsesModal markup (HTML only, not its JS) — lines 2218-2257, 13 occurrences
    (10 was an undercount). All converted except 2 documented exceptions: `#responsesModal`/
    `#respSubEmpty` `.style.display`.
  - [x] 6.3d-JS: same JS-generated-string check as 6.3c-JS, done in 8 batches across both
    script blocks (main block ~857-2066, second block ~2264-2558) rather than a strict
    JS-1/JS-2 split — all of it was fresh-render template-literal/string-concat markup (safe
    to convert wholesale) except the same documented per-property exceptions already listed
    above (dynamic avatar-gradient `background`s in `rowTemplate()`/`searchEnsemble()`/
    `cmRenderStudents()` were also left inline, matching the classes.html avatar-gradient
    precedent — not design tokens). Also fixed the `#actTip`/"Teaching note" span duplicate
    noted during 6.3d-2 (JS-generated equivalent inside `renderActivity()` still had
    `color:var(--by-yes-deep)` inline). Final count: 330 -> 16 `style=` occurrences file-wide,
    all 16 documented exceptions (listed above).
  - [x] 6.3d-verify: full test suite (89/89 passing) + Claude-in-Chrome browser verification
    against the user's running dev server — KPI hero, week-strip/activity-box/live-card,
    Recent Challenges list + click-through to the responses submodal, roster panel, class
    search dropdown (student result), student drawer, classModal (Students tab + Challenge
    tab), month view drawer. Zero console errors caused by the CSS conversion. **Found and
    documented two pre-existing JS bugs, unrelated to this conversion and NOT fixed here (out
    of scope for a mechanical style-attribute pass):**
    1. `cmOpenChallengeDetail()` replaces the responses-modal `<footer>`'s `innerHTML` with a
       delete button, which destroys the `#respSubEmpty` element living inside that footer in
       the static markup — so the "no responses yet" empty state can never actually show
       after the first challenge is opened (the captured `subEmpty` reference goes stale).
       Confirmed via live DOM inspection this behavior is identical before/after the Tailwind
       conversion (a JS logic ordering issue, not a styling one).
    2. `CHALLENGE_PROMPTS` is declared `const` inside the first `<script>` block's IIFE
       (~line 1159) but referenced by `cmShufflePrompt()` in the second, separate `<script>`
       block (~line 2465) — a `ReferenceError: CHALLENGE_PROMPTS is not defined` fires every
       time the Challenge tab is opened in the class modal. Confirmed pre-existing (a JS
       scoping issue across the two IIFEs, not something the style conversion touched).
  - Commit per substep: `phase(6.3d-N): [section] — ensemble_room.html`
  - **Phase 6.3d is now closed.** `ensemble_room.html`: 330 -> 16 `style=` occurrences (all
    documented exceptions). Two pre-existing JS bugs found during verification (see above) —
    left for a future bugfix session, not blocking. Next: 6.3e (7 remaining files).

- [x] 6.3e Replace styles in the remaining 7 files. **DONE 2026-09-23 — all 7 files
  converted and browser-verified** (profile, callboard, reports, comms, finances,
  activity_log, scene_library). See the per-file entries below for full detail.
  - [x] 6.3e-1 profile.html (142) — **DONE 2026-09-07 (Cowork session), browser-verified.**
    Done as 3 substeps instead of the estimated 2 (header/nav/sidebar; main content sections;
    JS-generated strings + classmates modal), same discipline as 6.3c/6.3d.
    - 6.3e-1a: toast, sidebar (logo, toggle, student-view badge, yes-and balance bar), mobile
      top bar, sticky header (points indicator, user-menu dropdown). Directly mirrored
      ensemble_room.html's already-converted header/sidebar markup (same structure, adapted
      for Student vs Teacher copy) rather than re-deriving the Tailwind mapping from scratch.
    - 6.3e-1b: Lifetime points hero (4 breakdown cards), My Classes grid, Live Challenge
      idle/active/locked states, Achievements, Volunteer Shifts link, Dispatch inbox, footer.
    - 6.3e-1c: JS-generated template strings (`_renderClassmateRow`, `_renderAvailable`,
      `_renderVoting`) and the classmates modal (slide-in drawer) markup.
    - **Found and fixed, pre-existing from 6.3d (not this substep): 10 elements in
      `ensemble_room.html`'s header/sidebar (lines 289-345) had TWO `class=` attributes on
      one tag** — e.g. `class="by-display" class="text-[20px] text-by-ink no-underline
      leading-none"`. Per the HTML parsing spec, a duplicate attribute is a parse error and
      the browser keeps only the FIRST occurrence, silently dropping the second — meaning the
      6.3d-1 Tailwind conversion for the sidebar logo, hamburger button, "Teacher view" badge,
      and "Next class" card was never actually taking effect live (no border, no background,
      wrong font size/underline), despite 6.3d's own browser-verification pass reporting
      "zero console errors" — a dropped duplicate attribute produces no console error, only a
      silent visual regression, so it was missed. Merged all 10 into single `class=`
      attributes via a script; confirmed 0 remaining `class="..." class="..."` occurrences
      anywhere in the vessel; Jinja parse and browser-verify (Claude in Chrome, live dev
      server, signed in as BigYes Admin) both confirmed the sidebar now renders correctly
      (border/background on the toggle button and badges, no underline on the logo).
      **Lesson for future substeps: grep for `class="[^"]*" class="'` after any inline-style
      conversion pass, not just after this one — a passing browser-verify with no console
      errors does not rule out a dropped duplicate attribute.**
    - **Caught and fixed a bug introduced during this substep's own JS-string conversion
      (1c)**: one converted line in `_renderClassmateRow`'s message-button builder ended up
      missing its closing `'` (a JS string literal left unterminated across a newline),
      which threw `SyntaxError: Invalid or unexpected token` in the browser console and
      silently broke the entire second `<script>` block (nothing after it — countdown timer,
      challenge accept/vote, classmate loading — would have run). Caught immediately by
      checking browser console after the first live load, not assumed clean from a visual
      screenshot alone. Fixed, then re-verified both `_renderClassmateRow` and
      `_renderAvailable`/`_renderVoting` (the other hand-edited JS-string blocks) by
      extracting every inline `<script>` block, neutralizing `{{ }}`/`{% %}` Jinja tags, and
      running `node --check` on each — both blocks now parse clean. **Lesson: for any
      substep that hand-edits JS string-concatenation blocks (not just static HTML), run a
      real JS syntax check (`node --check` on the extracted, Jinja-neutralized script) before
      calling it browser-verified — a visual screenshot can look correct even when a later
      script block silently failed to execute.**
    - Verification: Jinja parse clean, `grep -c style=` 142 -> 14 (all 14 remaining are
      documented exceptions — JS-mutated single properties, dynamic per-item/per-user
      gradient tints, and one pre-existing one-off indigo "Upcoming" chip color that isn't
      part of the by-* token set, left as-is rather than inventing a new token). 0 duplicate
      `class=` attributes (fixed the ensemble_room.html regression above, avoided introducing
      any new ones here). Browser-verified live (Claude in Chrome, `bigyes.lvh.me:5004`,
      signed in as BigYes Admin, `/profile` and `/ensemble-room`): header/sidebar, points
      hero, My Classes grid with live-loaded classmate rows + message buttons, classmates
      modal drawer, Live Challenge idle state, Achievements, Volunteer Shifts link — all
      correct, zero console errors after the fix above. **Not verified live** (no test data
      available for this account in this session): Live Challenge active/countdown and
      locked/result states, and the Dispatch inbox section (both are conditional on state/data
      this session didn't have a way to trigger) — the conversions there are property-preserving
      color/background swaps only, same low-risk pattern as everything else in this pass, but
      flagging per standing practice rather than claiming full coverage.
    - Commit (bigyes vessel): `phase(6.3e-1): replace inline styles with Tailwind utilities —
      profile.html; fix duplicate class= regression — ensemble_room.html`
  - [x] 6.3e-2 callboard.html (102) — **DONE 2026-09-07 (Cowork session), browser-verified.**
    Single substep — the file's repeating patterns (bare `<section>` borders, header
    `border-bottom`s, 17x17 icon SVGs, panel-title divs, `by-eyebrow` labels, `px-6 py-N`
    loading/empty-state placeholders) were identical across the static Jinja markup, the
    JS-generated blast-log/inbox-activity/email-log/template-list renderers, *and* the
    Message Detail Drawer, so — same lesson as profile.html — this was one unified
    count-verified replacement pass (66 distinct (old,new,count) tuples covering 100 of the
    102 `style=` occurrences), not split into static-vs-JS sub-passes.
    - Extends `backstage_layout.html`; confirmed the same `by-*` Tailwind color tokens and
      the `.hairline` helper class (`border-color:var(--by-bd-soft) !important`, i.e.
      `#D4C9B3` — not a `by-*` palette color) are available here. Established a new
      reusable conversion for `border-bottom/left/right:var(--by-bd-soft)`: pair a Tailwind
      `border-*` width utility with the existing `hairline` class instead of an inline style
      or an arbitrary-hex bracket class, e.g. `border-b hairline`, `border-l hairline`.
    - New exception category confirmed: a 3-way JS ternary (`roleStyle` in
      `cbSearchStudents()`) choosing background+color for stage_manager/teacher/other —
      stage_manager and other use known `by-*` tokens but teacher uses a one-off
      `#E0EEE8`/`#1D6138` pair (matching `.cb-badge-teacher`, itself outside the `by-*`
      palette). Converted every *static* property on the badge span (font, size, weight,
      tracking, case, padding) to Tailwind classes and left only `style="${roleStyle}"`
      inline — same partial-conversion pattern as a mixed-token ternary, applied here to a
      3-way JS variable instead of an inline conditional expression.
    - Two binary ternaries between known `by-*` tokens (blast-log-detail KPI card
      backgrounds: `readCount>0`/`replyCount>0` choosing `by-yes-soft` vs `by-bg-2`, and the
      `replyCount` KPI's text color choosing `by-yes-deep` vs `by-ink-4`) converted to
      JS-computed conditional class strings, e.g.
      `` `${readCount>0?'bg-by-yes-soft':'bg-by-bg-2'}` ``, per the established precedent.
      The sibling `readCount` KPI's text color ternary (`#2A8A4F` vs `by-ink-4`) was **not**
      converted — one branch is a one-off hex (matching `.cb-badge-sent`'s green, outside the
      `by-*` palette) — left as a documented exception, consistent with the roleStyle case
      above. Same reasoning applied to the Inbox Activity read-receipt ternary: the "Read"
      literal (`color:#2A8A4F`) stays inline, the "Unread" literal (`color:var(--by-ink-3)`)
      converted to `text-by-ink-3`.
    - Verification: Jinja parse clean. `node --check` on the single 460-line
      Jinja-neutralized `<script>` block: clean. `grep -c style=` 102 -> 4 (all 4 documented
      exceptions: the `cb-target-chip` Jinja-conditional+JS-mutated `display` toggle — same
      exception class as ensemble_room.html/profile.html's JS-display-toggle elements — plus
      the three above: `roleStyle`, the `readCount` hex-mixed color ternary, and the "Read"
      hex literal). 0 duplicate `class=` attributes introduced (checked file-wide). Browser-
      verified live (Claude in Chrome, `bigyes.lvh.me:5004`, signed in as BigYes Admin,
      `/backstage/callboard`): Directives Composer (member search dropdown incl. the
      teacher/student roleStyle badges, class selector, broadcast presets, target chip),
      Transmission Log tabs (Blasts + Inbox Activity, including a live-sent test blast to
      verify the prepended blast row and the full Message Detail Drawer — KPI cards, meta
      row, message body, recipient thread row), Email Send Log, and Email Template Editor —
      all correct, zero console errors throughout.
    - Commit (bigyes vessel): `phase(6.3e-2): replace inline styles with Tailwind utilities —
      callboard.html`
  - [x] 6.3e-3 reports.html (94) — **DONE 2026-09-07 (Cowork session, continued x3),
    browser-verified.** Single substep, same unified-pass methodology (42 distinct
    (old,new,count) tuples, 81 total occurrences, all matched on the first script run).
    - New token discovered: this file's badge/status colors (`--by-badge-green-text`,
      `--by-badge-green-bg`, `--by-badge-yellow-text`, `--by-badge-red-bg`) live in a
      separate `static/css/tokens.css` file, not in `backstage_layout.html`'s `:root` block,
      and — critically — are **not** in the Tailwind `colors` config either, so they have no
      `text-by-badge-*` / `bg-by-badge-*` utility class. Any ternary mixing one of these with
      a real by-* token (e.g. net-profit/reliability/slow-probability color logic —
      `by-badge-green-text` vs `by-tomato`, or a 3-way with `by-yes` added) was left inline as
      a documented exception, same rule as callboard.html's roleStyle/hex cases. A handful of
      *literal* hex one-offs (`#166534` — coincidentally the same value as
      `--by-badge-green-text` but hardcoded rather than var()'d, and `#7B5EA7`, an
      unregistered purple used only for "Discount ticket" styling) are exceptions for the
      same reason. Where a ternary's only two branches were real by-* tokens (KPI
      `danger` flag: by-tomato vs none; Role Shortage `shortage_pct` bar: by-tomato vs
      by-yes), converted to a JS-computed conditional class per the established precedent.
    - New token confirmed reusable: `box-shadow:var(--by-sh-1)` (`4px 4px 0 0 var(--by-ink)`)
      is exactly the Tailwind `boxShadow.by-hard` value already in `tailwind.config` →
      `shadow-by-hard` class, used on the four report cards.
    - One genuinely dynamic inline style intentionally left untouched (not an exception in
      the "missing token" sense, just not expressible as a static class): `chartBox()`'s
      canvas-wrapper `height:${height}px` — a JS parameter, not a ternary between known
      values. Same reasoning applies to the *width* half of the two progress-bar-fill divs
      (`slow_probability_pct`/`reliability_pct`) even though their *background* ternaries are
      exceptions for the token reason above — width stayed inline either way since percentage
      values are computed per-row, not a fixed set of classes.
    - Verification: Jinja parse clean. `node --check` on the single 554-line
      Jinja-neutralized `<script>` block: clean. `grep -c style=` 94 -> 14 (13 documented
      token/hex exceptions + the one dynamic chart-height value). 0 duplicate `class=`
      attributes (double-checked every replacement against its exact surrounding tag before
      running the script this time, having internalized the lesson from ensemble_room.html —
      in particular the two spots here where a bare `style=` fragment sat right after an
      *existing* `class="..."` attribute, e.g. `class="val" style="..."` and
      `class="rpt-card" style="box-shadow:...)"`, both merged into one `class=` rather than
      appended as a second one). Browser-verified live (Claude in Chrome, `bigyes.lvh.me:5004`,
      signed in as BigYes Admin, `/backstage/reports`, real seeded data — 22 shows, 9
      volunteers): filter bar, KPI strip, all four report cards (Alpha/Beta/Gamma/Delta)
      including Chart.js canvases, Show Detail and Student Detail tables, the Slow-Period-Risk
      and Volunteer-Reliability and Role-Shortage progress-bar tables (confirmed the converted
      binary bg-by-tomato/bg-by-yes shortage bar renders the correct color) — all correct,
      zero console errors. Noted but explicitly out of scope: pre-existing data-layer bugs
      unrelated to this styling pass (several table cells render the literal string
      "undefined" — a JS/API field-name mismatch, not a CSS regression; not touched).
    - Commit (bigyes vessel): `phase(6.3e-3): replace inline styles with Tailwind utilities —
      reports.html`
  - [x] 6.3e-4 comms.html (59) — **DONE 2026-09-07 (Cowork session, continued x4),
    browser-verified.** Single substep, same unified-pass methodology (49 distinct
    (old,new,count) tuples, 57 total occurrences, all matched on the first script run).
    Structural difference from 6.3e-1..3: comms.html is a **standalone page** (no
    `{% extends "backstage_layout.html" %}`) with its own duplicated inline `tailwind.config`
    and `:root` block, plus mobile-only markup (`.by-mob-bar`/`.by-mob-drawer`) not present
    in the other backstage templates — browser-verified separately at a narrow viewport.
    - New nuance discovered (first use this phase): a **literal hex that exactly matches a
      registered Tailwind `by-*` token's value** — `#141210` (`by-ink`) and `#5C544A`
      (`by-ink-3`) in the user-pill name/role text — is convertible, unlike reports.html's
      badge-color literals which had no matching Tailwind class. `#fff`/`#000` one-offs
      (avatar border, tx-panel header text/close-button) stayed inline/mapped to built-in
      `text-white` only where genuinely static.
    - New rule applied (first use this phase): where an `onmouseover`/`onmouseout` handler
      directly **overwrites a property that is also in the static style** (the tx-panel close
      button's `background`, the Send button's `box-shadow`), the whole `style=` attribute was
      left as a **full exception** rather than risk a partial split. Where JS only ever sets a
      property **not present** in the original static style (the reply textarea's
      `onfocus`/`onblur` toggling `boxShadow`, never part of its static declaration), the
      static properties converted fully and the JS handlers were left untouched.
    - Partial conversion (established pattern, reused): the avatar span — static props
      (size, radius, font, color) moved to classes; the `linear-gradient(...)` background and
      one-off `#000` border stayed inline (both established exception types). Also the
      `statusCls` 3-way ternary span — extracted `font-weight:700` to `font-bold`, left
      `color:${statusCls}` inline since one branch (`#2A8A4F`) isn't a Tailwind-mapped token.
    - The JS-built log-row (`renderLogRow`, ~line 820) mirrors the Jinja-rendered log-row
      markup (~line 477) almost verbatim — the three shared tag-only merges (`by-eyebrow mb-1`
      → `+text-by-yes-deep`, etc.) were written as count=2 replacements covering both call
      sites in one entry rather than duplicated, confirmed correct by browser-verifying a
      live-sent blast's row rendering identically to the Jinja-rendered ones.
    - Verification: Jinja parse clean. `node --check` on the 251-line Jinja-neutralized
      `<script>` block (lines 606–856): clean. `grep -c style=` 59 -> 4 (all 4 documented
      exceptions: avatar gradient/border, tx-panel close button, Send button, statusCls
      ternary). 0 duplicate `class=` attributes (file-wide check). Browser-verified live
      (Claude in Chrome, `bigyes.lvh.me:5004`, signed in as BigYes Admin, `/backstage/comms`):
      Directives Composer, empty-state Transmission Log, a live-sent test blast (log row
      rendered correctly), the Transmission Detail modal (header, meta bar with DELIVERED
      status color, original message, conversation thread list, reply textarea + Send
      button), and the mobile drawer at a 420px viewport (Studio · BCN header, Finances ✦ nav
      item, active Comms state) — all correct, zero console errors throughout.
    - Commit (bigyes vessel): `phase(6.3e-4): replace inline styles with Tailwind utilities —
      comms.html`
  - [x] 6.3e-5 finances.html (51) — **DONE 2026-09-23 (Cowork session, continued x5),
    browser-verified.** Single substep. Unlike comms.html, finances.html **extends**
    `backstage_layout.html` (shares its Tailwind config and `:root` token block). Given the
    unusually high number of near-identical `<th>`/`<td>`/`<tr>` opening tags across two
    similar tables (Class Financials, Show Financials), candidate strings were extracted with
    a Python regex pass (`re.finditer(r'style="[^"]*"', src)` + tag-boundary lookback) rather
    than manual grep, to eliminate the whitespace/attribute-order transcription risk seen in
    reports.html's near-miss. One 31-tuple replacement script (47 total occurrences) matched
    on the first run.
    - New nuance discovered (first use this phase): `--by-success-green` is defined in
      `static/css/tokens.css` and is registered as a Tailwind color **only** via local
      `tailwind.config` overrides inside `admin.html`/`classes.html`/`ensemble_room.html` —
      it is **not** in `backstage_layout.html`'s shared config, so `text-by-success-green`
      would silently generate a non-existent class for any template (like finances.html) that
      extends the layout without its own override. The 4 occurrences (Net Balance value, two
      per-row `b.net` cells across both tables, Class Totals footer sum) were initially left
      as documented exceptions on this basis.
    - New nuance discovered (first use this phase): a binary background ternary between two
      **real, registered** Tailwind tokens (`by-yes`/`by-bg`, the Net Balance KPI card) is
      convertible — same precedent as reports.html's `shortage_pct` ternary.
    - New exception category discovered, then resolved as a live bug fix: the "Restricted ✦"
      badge's inline `display:inline-block` sits alongside `class="hidden lg:inline-block"` —
      inline styles always beat classes in specificity, so the class's responsive intent was
      being fully overridden **at every viewport**, not just preserved at desktop width. This
      existed identically in the pre-conversion source (not a regression introduced by this
      phase) but was only caught via live browser verification at a 420px viewport, where the
      badge was still visible when it should have been hidden. **User decision: fix now** —
      the inline `style="display:inline-block;"` was dropped entirely, leaving
      `class="hidden lg:inline-block ..."` to control visibility correctly on its own.
    - **User decision: fix now** — the `--by-success-green` gap was fixed at the shared-layout
      level rather than left as a permanent per-file exception: added
      `--by-success-green:#2A8A4F;` to `backstage_layout.html`'s `:root` token block (matching
      `tokens.css` exactly), so all 4 finances.html ternaries — and any other page extending
      the shared layout — now resolve the CSS custom property correctly. The 4 `style=`
      attributes themselves were **not** converted to `text-by-success-green` classes (still
      not registered as a Tailwind color in the shared config — that's a separate, larger
      change with more blast radius); they remain documented exceptions, but now render the
      correct green color via the fixed underlying CSS variable rather than falling back to
      inherited ink-black.
    - Verification: Jinja parse clean on both `finances.html` and `backstage_layout.html`.
      `grep -c style=` 51 -> 4 (all 4 are the `--by-success-green` exceptions described
      above). 0 duplicate `class=` attributes (file-wide check, both files). Inline `<script>`
      block (filter-preset buttons, date math) never touches inline styles — confirmed
      unaffected. Browser-verified live (Claude in Chrome, `bigyes.lvh.me:5004`, signed in as
      BigYes Admin, `/backstage/finances`, after re-authenticating a session that had expired
      from ~12 days of inactivity): filter bar (Quick range presets, date pickers), all three
      KPI cards including the Net Balance background ternary rendering the correct color for
      `net_balance >= 0`, the Class Financials table (all columns, footer totals row, now
      correctly green for positive `net` values), the Show Financials table, and the
      Restricted badge's responsive visibility — confirmed hidden below 1024px and visible at
      desktop width after the fix, both via direct screenshot comparison. Zero console errors
      throughout (one pre-existing, unrelated `cdn.tailwindcss.com should not be used in
      production` warning, present on every BigYes backstage page, not a new issue).
    - Commit (bigyes vessel): `phase(6.3e-5): replace inline styles with Tailwind utilities —
      finances.html; fix Restricted-badge responsive visibility and add missing
      --by-success-green token to backstage_layout.html`
  - [x] 6.3e-6 activity_log.html (30) — **DONE 2026-09-23 (Cowork session, continued x6),
    browser-verified.** Single substep. Extends `backstage_layout.html`. All 30 `style=`
    occurrences categorized via the same Python regex extraction pass as finances.html; one
    25-tuple replacement script (30 total occurrences) matched on the first run.
    - Structural note: unlike every prior 6.3e file, **zero full exceptions** this file —
      every occurrence converted, either fully or as a partial split.
    - New pattern extended (reuses the finances.html Restricted-badge / comms.html statusCls
      precedent): the role-badge 3-way Jinja ternary (`stage_manager`/`teacher`/else), where
      the `teacher` branch uses `--by-success-green` — still not a registered Tailwind color
      in the shared config (only the raw CSS variable itself was added there in 6.3e-5) — was
      **partially** converted: static properties (font, size, weight, tracking, case, padding)
      moved to classes, only the background/color ternary stays inline.
    - New nuance (first use this phase): the same partial-conversion split was mirrored
      **inside the `<script>` block's JS-built drawer markup** (`openEntry`'s `roleStyle`
      ternary, computed in JS exactly like the Jinja version) — confirmed via Tailwind's Play
      CDN MutationObserver picking up classes introduced only in dynamically-inserted
      `innerHTML` markup (same precedent established in comms.html's `renderLogRow`), verified
      live by opening the detail drawer for both an empty-role and an `OWNER`-role entry.
    - Verification: Jinja parse clean. `node --check` on the Jinja-neutralized `<script>`
      block: clean. `grep -c style=` 30 -> 2 (both are the documented role-badge ternary
      partial-exceptions, Jinja-side and JS-side). 0 duplicate `class=` attributes.
      Browser-verified live (Claude in Chrome, `bigyes.lvh.me:5004`, signed in as BigYes
      Admin, `/backstage/activity-log`): filter bar (Name/Role/From/To + Filter/Clear),
      the log table (When/Who/Role/Action columns, `-` and `OWNER` role badges both rendering
      correct colors), opening the Activity Detail drawer for two different entries (header,
      Who/Role/Date/Time grid, Action box), and closing it via an overlay click. Zero console
      errors (aside from the pre-existing, unrelated `cdn.tailwindcss.com` production
      warning present on every backstage page).
    - Commit (bigyes vessel): `phase(6.3e-6): replace inline styles with Tailwind utilities —
      activity_log.html`
  - [x] 6.3e-7 scene_library.html (6) — **DONE 2026-09-23 (Cowork session, continued x7),
    browser/computed-style-verified.** Trivial substep as planned. Extends
    `backstage_layout.html`. All 6 `style=` occurrences extracted via the same Python regex
    pass; one 6-tuple replacement script (6 total occurrences) matched on the first run.
    **Zero exceptions — full conversion, 6 -> 0 `style=` occurrences.**
    - New nuance discovered (first use this phase): `box-shadow:var(--by-sh-1)` resolves to
      `4px 4px 0 0 #141210` (by-ink) — an **exact match** to the Tailwind config's registered
      `by-hard` boxShadow token, so `shadow-by-hard` is convertible. Same precedent as the
      hex-matches-color-token rule (6.3e-4), extended to box-shadow tokens for the first time.
    - Verification wrinkle: this vessel has **zero scene-library categories seeded**, so the
      category-card/pill/badge markup (3 of the 6 converted spots) never renders on the live
      page — there's no "add category" UI, only "add prompt to an existing category". The
      other 3 (header background, `h1` color, legend paragraph color) were confirmed directly
      on the live page. For the unrenderable 3, verified via `insertAdjacentHTML` (matching
      this file's own `addEntry()` JS pattern) plus a short delay before reading
      `getComputedStyle` — an immediate synchronous check (via plain `createElement` +
      `className`, no delay) gave **false negatives** for every custom/arbitrary class
      (`bg-by-yes`, `border-by-ink`, `shadow-by-hard`, `text-[10px]`, etc.) because Tailwind's
      Play CDN generates on-demand CSS for newly-seen classes asynchronously after a DOM
      mutation, not synchronously — a ~400ms wait after `insertAdjacentHTML` resolved all of
      them correctly (exact rgb/px/font matches for every converted property). Noting this as
      a verification-methodology gotcha for any future JS-DOM-based Tailwind class check.
    - Verification: Jinja parse clean. `node --check` on the JS block (`extra_js`, no Jinja
      inside it): clean. `grep -c style=` 6 -> 0. 0 duplicate `class=` attributes. Zero
      console errors on `/backstage/scene-library` (aside from the pre-existing, unrelated
      `cdn.tailwindcss.com` production warning present on every backstage page).
    - Commit (bigyes vessel): `phase(6.3e-7): replace inline styles with Tailwind utilities —
      scene_library.html`
  - [x] 6.3e-verify: browser/computed-style-verified every file in this phase after its own
    substep landed (see each entry above) — **Phase 6.3e is now fully closed** (7/7 files).
  - Commit per file: `phase(6.3e-N): [file] — replace inline styles with Tailwind utilities`
  - **Actual total for 6.3c+6.3d+6.3e: 7 substeps for 6.3e alone** (profile, callboard,
    reports, comms, finances, activity_log, scene_library), each = 1 vessel commit + 1 parent
    pointer-advance commit + a browser-verify — matching the established per-substep cadence.
    Two pre-existing bugs were also fixed along the way (finances.html's Restricted-badge
    responsive visibility, and the missing `--by-success-green` token in
    `backstage_layout.html`'s shared `:root` block) — see the 6.3e-5 entry.


**After 6.3c/6.3d/6.3e — remaining Phase 6 items before it can be called closed:**
- [x] 6.11 `admin.html`'s dead `show_section`/`mock_preview`/`openDeleteAllShows` code — **DONE
  2026-09-23**, see the full write-up under the original 6.11 entry (Phase 6 section) for the
  three decisions (user-approved via AskUserQuestion) and the fix.
- [x] 6.12 ticket-tier add/render field-name mismatch — **DONE 2026-09-23**, see the full
  write-up under the original 6.12 entry (Phase 6 section) for the fix. Surfaced a bigger,
  separately-tracked gap while fixing it — see 6.12b below.
- [x] 6.12b **DONE 2026-09-26 — ticket tiers persist, live-verified.** **NEW, found 2026-09-23 while fixing 6.12.** Ticket-tier add/GET/update/delete are
  all non-persisting stubs — nothing is saved to a database, so tiers vanish on reload even
  after 6.12's field-name fix. Needs a real `ticket_tiers` table/model wired into
  `vessel_engine/routes/bigyes.py`'s four `/api/show/.../ticket-tier(s)/...` routes. Flagged as
  a higher-priority product-data-risk follow-up, not routine backlog — user's explicit call.
  **2026-09-25: user chose to do this before Phase 7, storage = new `{prefix}_ticket_tiers`
  table (AskUserQuestion).** Split per Rule S2 (routes/bigyes.py is already 424 lines, over
  Law 2's 400, so new code must not land there):
  - [x] 6.12b-1 **DONE 2026-09-25** (10 DB tests). New `vessel_engine/db/bigyes/ticket_tiers.py`: lazy `_ensure_ticket_tier_schema()`
    (same pattern as trophies/challenges), `get_ticket_tiers`, `add_ticket_tier`,
    `update_ticket_tier`, `delete_ticket_tier`, `delete_ticket_tiers_for_show`. Re-export via
    `vessel_engine/db/__init__.py`. `delete_show`/`delete_all_shows` also clear tiers.
    Tests: `tests/test_ticket_tiers.py` (DB layer).
    Commit: `phase(6.12b-1): add persisted ticket_tiers table + db functions`
  - [x] 6.12b-2 **DONE 2026-09-25** (11 API tests; also added `get_show()` to db/bigyes/shows.py
    and removed 4 pre-existing unused imports from routes/bigyes.py, now 369 lines). Move the four ticket-tier routes out of `routes/bigyes.py` into a new
    `routes/bigyes_ticket_tiers.py`, wired to the db functions (show must exist → 404 otherwise).
    Route tests added to `tests/test_ticket_tiers.py`.
    Commit: `phase(6.12b-2): persist ticket tiers through the API`
  - [x] 6.12b-3 **DONE 2026-09-26** (Claude in Chrome, Saturday Mainstage sh_2ca42b23: add → reopen
    → reload → delete → reload all correct, zero console errors). Live browser check: add tier → close/reopen Show Costs & Fees drawer → reload →
    tier still there; delete → gone after reload. Close out 6.12b.
- [x] 6.8b one final full visual/CSS-network-tab inspection pass across BigYes — **DONE
  2026-09-23**, see the full write-up under the original 6.8b entry (Phase 6.8 section) for
  the hex-audit results, the live visual/network pass, and the two bugs found and fixed.
- [ ] 6.13 **NEW, found 2026-09-26 during 6.12b-3 — small backlog, not blocking Phase 7.**
  (a) BigYes `login.html` line ~169 shows "Forgot password? Ask your Stage Manager." as plain
  text even though a working `/forgot-password` route exists — link it. (b) BigYes has no
  `forgot_password.html`/`reset_password.html`; it falls back to templates_forge/school's
  unthemed versions — add BigYes-styled ones (all strings through `_()`). (c)
  `tests/test_familiar_security.py::TestUploadHygiene::test_unknown_slug_is_rejected` takes no
  fixture and hits the real platform DB — fails on a fresh clone/snapshot; give it `seeded_platform`.
  (d) Docs drift: AI_LAWS.md Law 11 and the kotodama skill tell AIs to run
  `scripts/babel_sync.sh <vessel> all`, which doesn't exist — the real script is
  `scripts/compile_translations.sh <slug> [locale]`. Fix the references.
- [x] **PHASE 6 CLOSED 2026-09-25** (user confirmed via AskUserQuestion). BigYes CSS scope
  checklist fully met. 6.12b handled next, before Phase 7; 6.5/6.6 remain carved out.
- [x] **Scope decision — answered by the user 2026-08-19: BigYes only.** Phase 6 closes once
  BigYes's inline-style conversion (6.3c/6.3d/6.3e) + 6.11 (decision) + 6.12 (bugfix) + 6.8b
  (final visual pass) are done. 6.5/6.6 (dojodesk/rayfitness CSS architecture) are explicitly
  carved out as separate, independently-tracked future tasks — dojodesk waits on its external
  reimport, rayfitness waits on its gym-template redo. Neither blocks Phase 7. (6.12b, found
  after this decision was made, does not block Phase 6/7 closure under the same "BigYes CSS
  scope" reasoning — it's a backend data-persistence gap, not a CSS task; tracked here for
  visibility.)

- [ ] 6.11 **NEW, found 2026-08-11 during 6.3b-3/6.3b-4 browser verification.** `admin.html`
  contains an `{% if show_section == 'shows_bookings' %}...{% elif == 'scene_library' %}
  ...{% elif == 'reports' %}...{% endif %}` chain (~lines 1114–1244). Only the first branch is
  reachable: `routes/bigyes.py`'s `backstage_shows()` is the only handler that renders
  `admin.html` with a matching `show_section` value. `/backstage/scene-library` and
  `/backstage/reports` are each served by their own dedicated route + template
  (`scene_library.html`, `reports.html` respectively) that never touch `admin.html` at all. The
  `scene_library`/`reports` branches inside `admin.html` are dead code — always false, unreachable
  by any URL, silently sitting there since at least whenever this section was written (not dated
  during this session's read of the file). Same *class* of bug as the CSS `<link>`-chain 404
  (6.3a) and the volunteer-shifts routing gap (6.9c): plausible-looking code that was never
  actually wired to a live path, discovered only by checking the browser instead of trusting the
  template's own structure.
  - **Also found in the same pass**: `{% if mock_preview %}` (admin.html line 640, the 6.3b-1/
    6.3b-2 mock design block) is *also* unreachable — `routes/settings.py`'s `dashboard()` never
    reads `request.args.get('mock_preview')` or passes `mock_preview` into
    `_build_bigyes_context()`'s context at all, so the variable is always Jinja-undefined
    (falsy) regardless of the `?mock_preview=1` query string MASTER_PLAN's own 6.3b-1/6.3b-2
    entries instruct verifying it with. Confirmed via a repo-wide grep for the string
    `mock_preview` in every `.py` file — zero matches outside `admin.html` itself.
  - **Not fixed here — this is a routing/behavior decision, not a CSS conversion task,** and
    fixing it is out of scope for Phase 6. Decide: (a) wire up `mock_preview`/the three
    `show_section` branches for real, or (b) delete the dead blocks outright (matches what
    already happened to `profile.html`'s equivalent `mock_preview` block per
    `bigyes-changelog.md`, which removed it entirely rather than fixing it). Until decided,
    6.3b-1/6.3b-2/6.3b-3(partial)/6.3b-4's Tailwind conversions inside these branches are real
    but **unverified in a browser and cannot be verified until one of the two options above
    happens** — noted, not blocking, since the conversions are low-risk mechanical property
    swaps consistent with everything else already verified live in this phase.
  - **Third instance found 2026-08-11 during 6.3b-5b browser verification**: `openDeleteAllShows()`
    (admin.html ~line 3995, opens `modal-delete-all-shows`) is defined but never referenced by any
    `onclick`/event listener anywhere in the file — no UI path reaches it. Unlike the other two
    instances above, this one calls a real, fully-implemented backend endpoint
    (`/api/shows/delete-all` → `delete_all_shows()`) — not a stub — it's just missing its
    trigger.
  - **Decisions (2026-09-23, re-confirmed all three findings fresh before asking, then asked
    the user via AskUserQuestion — a decision task, not something to decide unilaterally):**
    1. Dead `scene_library`/`reports` `show_section` branches → **delete** (their real,
       actively-maintained equivalents already live in `scene_library.html`/`reports.html`).
    2. Dead `mock_preview` design-mockup block → **delete** (matches what already happened to
       `profile.html`'s equivalent block).
    3. `openDeleteAllShows()`/the "Nuclear Option" modal → **wire up a real trigger button**,
       since the feature is fully built end-to-end and only missing its entry point.
  - **Fix (2026-09-23)**: in `admin.html` — removed the `{% if mock_preview %}...{% else %}`
    wrapper (kept only the real `{% else %}` content, which is what has always actually
    rendered); removed the dead `scene_library`/`reports` `{% elif %}` branches, leaving a
    single `{% if show_section == 'shows_bookings' %}...{% endif %}`; removed the now-orphaned
    `clearSceneLibrary()`/`exportReport()` JS functions, whose only callers were the buttons
    inside the two deleted branches (`renderSceneLibrary()`/`_sceneLog`, used by the live
    Spontaneity-Engine save flow, were left untouched — they already no-op today since their
    target DOM elements never existed in production, so this changes no runtime behavior);
    added a "Delete All" button (`#btn-sb-delete-all`, tomato/danger styling matching the
    per-show delete button) to the Shows & Bookings page header, wired to the existing
    `openDeleteAllShows()`.
  - **Verification**: Jinja parse clean; `node --check` clean on all 13 `<script>` blocks;
    confirmed zero remaining references to `clearSceneLibrary`/`exportReport` and exactly the
    expected two references to `openDeleteAllShows` (the new button + its definition).
    Live-verified all three routes admin.html backs — `/dashboard`, `/performers`,
    `/backstage/shows` — render cleanly with zero console errors. Opened the new "Delete All"
    button's confirmation modal to confirm the wiring reaches it end-to-end, then closed via
    "Actually, Never Mind" without confirming — the destructive action itself was not
    exercised (all 22 shows still present afterward).
  - Commit: `phase(6.11): delete dead show_section/mock_preview branches, wire up Delete All
    Shows button` (vessel repo, `instances/bigyes`)

- [x] 6.12 **NEW BUG, found 2026-08-11 during 6.3b-6 browser verification. FIXED
  2026-09-23.** Ticket-tier add/render was broken for every show, unrelated to CSS: `POST
  /api/show/<id>/ticket-tiers/add` returned `{capacity, id, label, price, sold}`, but
  `renderSfinTiers()` (admin.html, "Money Things" drawer) reads `t.quantity`, `t.unit_price`, and
  `t.tier_type` off the returned tier object — none of which existed on the response. Result:
  every added tier displayed as `undefined × €NaN = €0.00` and its type badge always fell back to
  its default gray color, regardless of which tier type (Full Price/Door/Discount/Other) was
  selected. Confirmed pre-existing: the interpolation expressions that read these three fields
  were not touched by 6.3b-6 (only the surrounding `style=`/`class=` attributes were converted),
  and the same lookup logic against the same object would have produced the identical failure
  under the old inline-style code. Reproduced live by adding a real tier via the Show Costs & Fees
  drawer on "Saturday Mainstage" and reading `_sfinTiers` directly; the test tier was deleted
  afterward, no lasting data change.
  - **Fix (2026-09-23)**: renamed the stub's fields in `vessel_engine/routes/bigyes.py`'s
    `api_show_ticket_tiers_add()` from `price`/`capacity`/`sold` to `quantity`/`unit_price`/
    `tier_type` — backend changed to match the frontend, per user decision, since the
    frontend's tier-based revenue math and full_price/door/discount/other badge coloring
    already assumed this shape and was the more invasive side to change. `tier_type` defaults
    to `'other'` when unset/missing (defensive only — the UI's `<select>` always sends one of
    the four valid values). No frontend changes were needed: `renderSfinTiers()`/
    `addSfinTier()`/`calcSfinNet()` already read the correct field names — the mismatch was
    entirely on the backend stub's side.
  - **New finding while fixing this (tracked separately as 6.12b, NOT fixed here)**: both
    `api_show_ticket_tiers()` (GET) and `api_show_ticket_tiers_add()` (POST) are explicitly
    stubs that never touch a database — GET always returns `tiers: []`, POST synthesises a
    response and never saves it, and `/update`/`/delete` are no-op stubs too. So even with
    fields aligned, an added tier only survives in the browser tab's in-memory `_sfinTiers`
    array and vanishes the moment the drawer is reopened or the page reloads. Flagged as a
    higher-priority product-data-risk follow-up (real ticket revenue silently not saved), not
    routine backlog — user's explicit call, 2026-09-23. See 6.12b above.
  - Verification: `ast.parse` syntax check on `bigyes.py` (clean, could not run the project's
    actual `pytest` suite from this session's sandboxed device shell — same `venv/bin/python3`
    symlink limitation noted under 6.8b; recommend the user run `pytest tests/ -q` themselves
    as a final sanity check). Live-verified via Claude in Chrome: reproduced the original
    repro (add a tier via "Saturday Mainstage"'s Show Costs & Fees drawer), confirmed
    label/qty/price/badge all render correctly, deleted the test tier afterward — no lasting
    data change.
  - Commit: `phase(6.12): fix ticket-tier add/render field-name mismatch (bigyes.py); flag
    stub non-persistence as separate follow-up (6.12b)`

- [x] 6.10 BUGFIX — header avatar does not update after saving the Config modal.
  **Found 2026-07-31 (Session 8)** while the user was visually verifying 6.3b-1. Reported as
  "avatar gets changed in config, but doesn't change in button itself". **Not caused by the
  6.3b-1 CSS work** — the mechanism is server/JS and predates this session; confirmed by reading
  the code, and by the fact that a page reload renders the new avatar correctly (the template
  path uses freshly-loaded `current_user_avatar`, the API path does not).

  **Two stacked bugs, both real, both confirmed by code reading — not theories:**

  1. **Stale response.** `api_profile_update_self()` in `vessel_engine/routes/settings.py`
     UPDATEs the `identities` row at line ~605, then at line ~626 builds its response from
     `(g.current_identity or {}).get('avatar')`. `g.current_identity` is a row snapshot assigned
     once per request in `vessel_engine/auth.py` (line ~84), before the handler runs — it never
     sees that UPDATE. So the endpoint **saves the new avatar and returns the old one**.
     `saveMyConfig()` then feeds `data.avatar_url` straight into `_updateHeaderAvatar()`, so the
     header button repaints with the avatar that was just replaced.

  2. **Raw value, never resolved.** `avatar_url` returns the raw stored string — `'char:N'`,
     `'gradient'`, or a `data:` URL — but `_updateHeaderAvatar()` assigns it directly to
     `img.src`. The JS already has `resolveAvatarUrl()` (line ~2007) for exactly this conversion
     and does not call it here. Even with bug 1 fixed, a character avatar would set
     `img.src = "char:3"` (broken image) and the `'gradient'` case would set `img.src = "gradient"`
     while *hiding* the gradient-initials span that should be showing.

  **Proposed fix — client-side, no server change needed for the visible symptom.**
  `saveMyConfig()` already computes `newAvatarRaw` (line ~3242). Pass
  `resolveAvatarUrl(newAvatarRaw)` to `_updateHeaderAvatar()` instead of `data.avatar_url`; this
  defeats both bugs at once, since the local value is neither stale nor unresolved. Line ~3247
  (`const avUrl = data.avatar_url || null`, used to repaint the roster row) has the same defect
  and should take the same value.
  **Server-side follow-up, same microstep**: stop returning a knowingly stale field — either
  re-read the identity row after the UPDATE, or echo back the submitted avatar. Leaving a
  response field that lies is what made this bug possible in the first place.
  **Test to add** (AI_LAWS §9 — no endpoint change without a test): assert that
  `POST /api/profile/update-self` with a new avatar returns that new avatar in `avatar_url`,
  not the previous one.
  - Commit: `fix(6.10): header avatar now updates after config save — stale + unresolved avatar_url`

  **Done 2026-08-19 (Session 10).** Both stacked bugs fixed as scoped:
  - Server (`vessel_engine/routes/settings.py::api_profile_update_self`): now echoes back the
    submitted `avatar` value directly when one was provided, instead of reading
    `g.current_identity` (a pre-request snapshot that never reflects this request's own UPDATE).
  - Client (`instances/bigyes/templates/admin.html::saveMyConfig`): `newAvatarRaw` is now computed
    before `_updateHeaderAvatar()` is called and passed through `resolveAvatarUrl()`, so the header
    button gets a real `img.src` (or `null` to fall back to gradient initials) instead of the raw
    stored string. The roster-row/card repaint (`avUrl`) uses the same resolved value — it had the
    identical defect.
  - New test `tests/test_profile_api.py::TestProfileUpdateSelfAvatar` — two cases: a second save to
    a different avatar returns the NEW value (would have returned the previous one pre-fix), and
    switching back to `'gradient'` doesn't echo a leftover char/data avatar.
  - Jinja parse verified clean on admin.html. Full suite: 69 passed (67 pre-existing + 2 new), run
    in a fresh venv against the real requirements files — see environment note below.
  - **Not committed from here** — see SESSION_STATE.md Session 10 for exact commands, vessel
    (bigyes) first, then parent.

  **Update, same session (2026-08-19) — two more real bugs found during browser verification,
  both fixed, both distinct from the original 6.10 scope:**

  1. **6.10 fix was incomplete** — `saveMyConfig()`/`_updateHeaderAvatar()` turned out to be
     duplicated in THREE places in bigyes, not one: `admin.html` (fixed first), `classes.html`
     (its own independent copy, no `resolveAvatarUrl()` at all), and
     `partials/_user_config_modal.html` (included by `profile.html` and `ensemble_room.html`,
     also missing `resolveAvatarUrl()`). Added the same `resolveAvatarUrl()` helper and the same
     `newAvatarRaw` fix to both remaining copies. Verified live via Claude in Chrome on
     `bigyes.lvh.me:5004/dashboard`: switched avatar to a character (header updated immediately,
     no reload) and back to gradient (header correctly reverted to initials), both via the
     `admin.html` copy — `classes.html`/the partial share the identical code shape and are
     covered by the same reasoning, not independently browser-verified this session.

  2. **New bug, unrelated to 6.10 — vessel static files were unreachable app-wide.** Every
     vessel template links its CSS via `url_for('static', filename='css/tokens.css')`, but
     Flask's default static route only ever serves `app.root_path/static/` (no `css/`
     subfolder there) — the real files live at `instances/<slug>/static/`. No route/blueprint/
     middleware anywhere served that path; templates get vessel-aware resolution via
     `vessel_engine/renderer.py`, but static assets never got an equivalent. All 5 CSS files
     (tokens/components/layout/nd-mode/overrides) 404'd on every single page, vessel-wide,
     apparently since Phase 6 began — masked on Tailwind-utility-heavy pages because `base.html`
     also loads Tailwind CDN with an inline config that duplicates the same palette as literal
     hex values, so only pages depending on the real CSS (like `login.html`, self-contained,
     doesn't extend `base.html`) showed it visually.
     **Fix** (`app.py`): disabled Flask's built-in static route (`static_folder=None`) and
     registered a replacement at the same `static` endpoint — resolves `instances/<slug>/static/`
     first (via `g.tenant`, already set per-request from the Host header), falls back to
     `app.root_path/static/` for admin-panel/engine-level assets. Zero template changes needed,
     since every template already calls `url_for('static', ...)`. New tests:
     `tests/test_vessel_static.py` (4 cases — vessel CSS served, missing-file 404, admin-panel
     fallback, cross-tenant isolation). Browser-verified live: all 5 CSS files now return 200 on
     `bigyes.lvh.me:5004/dashboard`.

  3. **Separate bug found in `login.html` itself, unrelated to either of the above.** Its
     self-contained `:root` block (deliberately not loading the shared `tokens.css`, since the
     page doesn't extend `base.html`) defined three custom properties circularly —
     `--by-ink: var(--by-ink)`, `--by-yes: var(--by-yes)`, `--by-tomato: var(--by-tomato)` — a
     CSS custom property referencing itself is invalid at computed-value time, so every rule
     using them (`--by-yes-block`'s background, `.login-card`'s hard-shadow border, `.btn-submit`,
     `.accent-bar`, `.field-input` borders) silently lost its value. Fixed by hardcoding the real
     values from `tokens.css` (`#141210`, `#FFC629`, `#E5482A`) directly, matching how the rest
     of that `:root` block is already written. Browser-verified live, before/after screenshots
     confirmed by the user.

  **Full suite after all three fixes: 73 passed** (69 prior + 4 new `test_vessel_static.py`).
  **Still not committed from here** (same reasoning as above) — see SESSION_STATE.md.

- [x] 6.4 Create `instances/bigyes/static/css/overrides.css` — **stale checkbox, fixed 2026-08-19: this was already done** (85 lines, real content, part of the 6.9/6.3b work along the way) but never checked off here, which was itself part of why Phase 6 looked less complete than it actually was.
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

- [x] 6.8b Visual inspection of each vessel — **DONE 2026-09-23 (Cowork session, continued x8)
  for BigYes** (the only in-scope vessel per the 2026-08-19 scope decision below; RayFitness
  and DojoDesk gap items are explicitly out of scope and left as-is, see their own bullets).
  - ~~BigYes: `components.css` and `layout.css` are committed but empty (0 bytes).~~
    Superseded by 6.9 (2026-07-16) — both files now hold the real, relocated CSS.
  - ~~BigYes: raw hex values remain in admin.html, comms.html, profile.html, classes.html,
    ensemble_room.html, reports.html, login.html (some legitimate — avatar tint gradients —
    some not).~~ **Resolved/confirmed clean 2026-09-23.** Audited all 7 files (regex-extracted
    every remaining hex literal outside each file's own `tailwind.config`/`:root` block).
    Every remaining occurrence is an already-documented exception from that file's own 6.3b/
    6.3c/6.3d/6.3e conversion phase: avatar-tint gradient palettes (admin.html, classes.html,
    ensemble_room.html — JS arrays of randomized non-token hex pairs), JS-mutated/ternary
    inline styles (comms.html's `statusCls`, profile.html's countdown-bar color logic),
    semantic report badge colors (reports.html's full-price/discount ticket colors, already
    its own documented exception category), and `<style>`-block CSS class rules using literal
    hex instead of a `var(--by-*)` reference (profile.html's `.chip-active .dot`, comms.html's
    `.badge-sent`/`.badge-failed`) — out of scope for `style=` attribute conversion entirely,
    since they were never inline attributes. `login.html`'s single remaining hex
    (`background: #FEF0ED`) is part of its already-fixed, intentionally self-contained
    `:root` block (see the circular-var bug fix above) — not a gap.
    Two purely cosmetic, optional touch-ups were found in `profile.html` (not fixed, not
    blocking): `bg-[#FFC629]`/`text-[#F4EEE2]` are arbitrary-value Tailwind classes that exact-
    match the `by-yes`/`by-bg` tokens — could become `bg-by-yes`/`text-by-bg` per the hex-
    matches-token rule established later in this session (6.3e-4), after profile.html's own
    6.3e-1 conversion had already happened. Left as a documented, low-priority nit.
  - RayFitness: `base.html` never wired to tokens.css/tailwind.config.js at all — still on Tailwind
    CDN + inline JS config with an unrelated dark theme. Low priority: user confirmed rayfitness is
    demo-only and will be deleted/reused as a template — do not invest design effort without asking.
    **Out of scope per the 2026-08-19 BigYes-only decision — untouched.**
  - DojoDesk: blocked entirely, needs external reimport (see SESSION_STATE.md). Skip until
    reimport. **Out of scope per the 2026-08-19 BigYes-only decision — untouched.**
  - **Live visual/network pass (new this session):** browser-verified every major BigYes route
    signed in as BigYes Admin — `/dashboard`, `/performers`, `/classes`, `/backstage/shows`,
    `/backstage/volunteer-shifts`, `/backstage/scene-library`, `/backstage/activity-log`,
    `/backstage/callboard`, `/backstage/finances`, `/backstage/reports`, `/profile`,
    `/ensemble-room` — zero console errors on any page (aside from the pre-existing, unrelated
    `cdn.tailwindcss.com` production warning present everywhere). Network tab confirmed all 5
    vessel CSS files (tokens/components/layout/nd-mode/overrides) still return 200 (no
    regression on the earlier vessel-static-routing fix). Discovered that `admin.html` is
    actually the shared template behind THREE routes (`/dashboard`, `/performers`,
    `/backstage/shows` render different `show_section` values of the same 5078-line file) —
    all three already independently browser-verified clean, which meaningfully de-risks 6.11's
    upcoming `show_section` decision.
  - **Two new bugs found and fixed** (both confirmed pre-existing, not caused by any 6.3
    conversion — user chose "fix now" for both, 2026-09-23):
    1. **Phantom `/gradient` 404 on every page load.** `vessel_engine/renderer.py`'s avatar-URL
       resolver didn't special-case the `'gradient'` sentinel value (meaning "show initials,
       no image") the way the client-side `resolveAvatarUrl()`/6.10 JS fix already does — so
       `current_user_avatar` ended up literally set to the string `"gradient"`, and
       `<img src="{{ current_user_avatar or '' }}">` rendered `src="gradient"`, which the
       browser resolved to a real (404ing) `/gradient` request on every single page view for
       any gradient-mode-avatar user (including BigYes Admin, the account used all session).
       Fixed by adding `elif raw_avatar == 'gradient': resolved_avatar = ''` alongside the
       existing `char:N` case — exact mirror of the already-verified 6.10 fix. Required a
       Flask dev-server restart (Python source change, not a template) — user restarted,
       re-verified via Network tab: 0 `/gradient` requests after restart, was 1 per page load
       before.
    2. **Literal "undefined" text rendering on `/backstage/reports`.** Two separate spots in
       `reports.html`'s Show Detail table: `classifyBadge(c)`'s `L[c]||c` fallback rendered the
       raw (missing) classification value as the badge label for shows with no gross/expenses
       data, and the date-subtitle line's `${s.show_type}` had no fallback at all. Both fixed
       to fall back to `'—'`. Distinct from the already-tracked 6.12 bug (that one is about
       ticket-tier add/render field names, not show classification/type). Template-only
       change, live immediately, browser-verified: both spots now show `—`.
  - Verification: `python3 -m ast.parse` on `renderer.py` (syntax OK — could not run the actual
    project test suite from this session's sandboxed device shell: the vessel's `venv/bin/
    python3` symlinks to `/Users/rulo/anaconda3/bin/python3`, a real path on the user's Mac not
    reachable from the isolated device-bridge VM; recommend the user run
    `pytest tests/ -q` themselves as a final sanity check, matching 6.8a's precedent). Jinja
    parse + `node --check` clean on `reports.html`. Live-verified all three fixes via Claude in
    Chrome after the user's server restart.
  - Commits: `phase(6.8b): fix gradient-sentinel 404 (renderer.py) and undefined-text
    fallbacks (reports.html); confirm BigYes hex-audit gap resolved`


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
- [x] 6.5.2 Build the procedural Familiar-name generator. **Done 2026-07-23.**
  - **Implemented**: `vessel_engine/familiars/name_fragments.json` (25 prefixes × 25 suffixes,
    occult register) + `vessel_engine/familiars/naming.py` (`generate_familiar_name()` — picks
    one of each, concatenates). New `vessel_engine/familiars/` package created (this phase's
    engine-side home, separate from `vessel_engine/modules/` — a Familiar has no module-system
    feature gating).
  - Verification (run yourself — no sandbox execution for this project):
    ```bash
    python -c "from vessel_engine.familiars.naming import generate_familiar_name; print([generate_familiar_name() for _ in range(20)])"
    ```
    Eyeball the 20 results for tone/length — flag any that read oddly and the fragment lists can
    be edited directly (they're data, not code).
  - Commit: `phase(6.5.2): add procedural Familiar-name generator`

- [x] 6.5.3 Integrate AI avatar generation for Familiars. **Done 2026-07-23.**
  - **Implemented**: `vessel_engine/familiars/avatar.py` — `generate_avatar(slug)` picks a random
    creature from a curated `SPECIES_CHOICES` list, builds the fixed style-guide prompt
    (`build_avatar_prompt()`), and calls Pollinations.ai (`_fetch_generated_image()`, a single
    keyless HTTP GET — no API key/`.env` entry needed). On any `requests.RequestException`
    (network error, timeout, bad response) it logs and falls back to the shared placeholder
    (`static/familiar_avatar_placeholder.svg`, also created this microstep) — never raises.
  - **Path correction, same microstep**: original plan (6.5.0/FAMILIARS.md draft) said
    `kotodama_admin/static/familiar_avatars/` — checked the repo first and found
    `kotodama_admin/` has no `static/` folder Flask actually serves (only repo-root `static/` is
    wired to Flask's default `static` endpoint, confirmed via `static/kotodama.css` existing
    there). Corrected to `static/familiar_avatars/<slug>.png` before writing any code against the
    wrong path — see FAMILIARS.md §4.2 for the full correction. Added `static/familiar_avatars/`
    to `.gitignore` (generated-at-runtime, tracked via the registry row instead); the placeholder
    SVG itself stays tracked as a real shipped asset.
  - **Vendor note**: Pollinations.ai was the recommended default from 6.5.0's research, not an
    explicitly confirmed pick — proceeded with it under the "continue until told to stop"
    instruction. The provider call is isolated in one function, so swapping later is contained.
  - Verification (run yourself — no sandbox execution for this project):
    ```bash
    python -c "from vessel_engine.familiars.avatar import generate_avatar; print(generate_avatar('test-familiar'))"
    ```
    Confirm it prints a dict with an `avatar_asset_path` under `static/familiar_avatars/` and a
    real `avatar_generation_prompt` string (network call succeeded), or the placeholder path with
    `avatar_generation_prompt: None` (network call failed, fallback worked as designed) — then
    check the resulting file exists at the reported path.
  - Commit: `phase(6.5.3): integrate AI avatar generation for Familiars`

### Deployment flow
- [x] 6.5.4 Add a dedicated "Familiars" section to the Scrying Pool sidebar with its own
  "New Familiar" deployment flow — fully separate from the Vessel conjure dialog, not an option
  inside it. **Done 2026-07-23.**
  - **Implemented**: `create_familiar()` in `shared_backend/services/familiar_service.py` —
    derives a slug from Familiar Name + Project Name (`_slugify()`, reusing `VALID_SLUG` from
    `scripts/provision_new_instance.py`), calls `is_slug_available()` (the cross-table check from
    6.5.1), creates `familiars/<slug>/` with a placeholder `index.html` and a plain git repo
    (`_create_familiar_folder()` — explicitly not a submodule, git failures are logged, not
    fatal), calls `generate_avatar()` from 6.5.3, and inserts the registry row.
  - Two new routes in `kotodama_admin/routes.py`: `GET /familiars` (list view) and
    `POST /familiars/summon` (creation form handler) — named "Summon"/"Bind Familiar" in the UI
    rather than reusing Vessels' "Conjure"/"Begin the Ritual", giving each concept its own ritual
    verb (you *conjure* a Vessel into being; you *summon and bind* a Familiar companion).
  - New template `kotodama_admin/templates/familiars_dashboard.html` (extends `base_admin.html`,
    same pattern as `tenant_detail.html`) + a `Familiars` sidebar nav entry in `base_admin.html`.
    Read `ENGINE_DESIGN.md` first, per its own design-authority rule — the summon dialog uses the
    `.scrim`/`.dialog` pattern, **not** a native `confirm()`/`alert()`/`prompt()` (ENGINE_DESIGN.md
    §"INVIOLABLE RULE"). Noted, not fixed: `tenant_detail.html` already violates this rule
    (`onsubmit="return confirm(...)"` on its suspend form) — pre-existing tech debt, flagged per
    AI_LAWS's "flag the discrepancy rather than silently picking one," not carried into new code.
    Scoped the whole section `data-element="aether"` (Spirit) — thematically fits "independent
    spirit companion" and is the shell's own default element.
  - Verification (run yourself — no sandbox execution for this project):
    ```bash
    python -c "from kotodama_admin.routes import admin_bp; print('ok')"
    python -c "from app import create_app; app = create_app(); print('ok')"
    ```
    Then manually: log into the Scrying Pool, click "Familiars" in the sidebar, summon a test
    Familiar (with and without a manual Familiar Name), confirm the folder/avatar/registry row
    all appear and the list view renders; attempt to reuse an existing Vessel's slug (via a
    matching Project Name/Familiar Name combo) and confirm it's rejected with a flash error.
  - Commit: `phase(6.5.4): add dedicated Familiars section and deployment flow to Scrying Pool`

- [x] 6.5.5 Add Familiar hosting: subdomain resolution + static serving with full security
  decisions applied. **Done 2026-07-23.**
  - **Architecture note**: implemented as an `app.before_request` hook
  (`resolve_and_serve_familiar()` in `vessel_engine/familiars_bp.py`), not a traditional Flask
    Blueprint with `@bp.route` — matches how `resolve_tenant()` already resolves Vessel tenancy
    in this codebase (Flask's built-in subdomain routing needs `SERVER_NAME` configured, which
    this project deliberately doesn't do, to support per-vessel custom domains). A Blueprint
    registered with no `url_prefix` would contest the same paths as `vessel_bp`; a
    `before_request` hook sidesteps that entirely and stays consistent with the existing pattern.
  - Registered in `app.py` right after `resolve_tenant()`, so `g.tenant` is already known —
    the hook only acts when `g.tenant is None` (no Vessel claimed the host), then looks up the
    same first-label slug against `familiars` (FAMILIARS.md §1.3) — `resolve_tenant()` itself is
    untouched, keeping the two lookups separate per AI_LAWS Law 10 in spirit.
  - Serving uses Flask's `send_from_directory()`, which already rejects path-traversal attempts
    with a 404 via Werkzeug's internal `safe_join` — no additional manual sanitization needed for
    serving (the upload endpoint in 6.5.6 still needs its own check, since that's write-side).
  - Sets `Content-Security-Policy` with the exact value from FAMILIARS.md §1.4. Does **not** set
    `X-Content-Type-Options`/`X-Frame-Options`/etc. itself — confirmed `app.py`'s existing
    `apply_security_headers()` `after_request` hook already applies those to every response
    app-wide (before_request short-circuits routing, not the after_request chain), so Familiar
    responses inherit them for free.
  - A missing Familiar folder returns a plain 404 to that Familiar's own visitors rather than
    raising — ownership of updating `health_status` belongs to 6.5.11, not this hook.
  - Verification (run yourself — no sandbox execution for this project): summon a test Familiar
    via the Scrying Pool (6.5.4), then visit its subdomain (`http://<slug>.lvh.me:5004`) and
    confirm the placeholder `index.html` renders; open the browser devtools Network tab and
    confirm the `Content-Security-Policy` header is present on the response; from that page's own
    JS console, run `document.cookie` (should show nothing from Kotodama's admin session) and
    `fetch('http://localhost:5004/admin')` (should fail — cross-origin, blocked by `connect-src
    'self'`). Full adversarial pass is 6.5.10 — this is just confirming the plumbing works.
  - Commit: `phase(6.5.5): add subdomain resolution and static serving for Familiar hosting, with CSP`

- [x] 6.5.6 Add an admin-only upload endpoint so KamiSama can push HTML/CSS/JS into a Familiar's
  folder after creation, from the Scrying Pool. **Done 2026-07-23.**
  - **File location corrected 2026-07-23 (post-6.5.12)**: originally landed in
    `familiar_service.py`, but the combined file hit 441 lines — over AI_LAWS Law 2's 400-line
    limit. Split by domain into `familiar_service.py` (creation + registry lookup) and a new
    `shared_backend/services/familiar_edit_service.py` (uploads + post-creation editing, this
    microstep and 6.5.7 both live there now). No behavior change, just a file split.
  - **Implemented**: `save_uploaded_file(slug, filename, file_storage)` in
    `shared_backend/services/familiar_edit_service.py` — two layers of defense: werkzeug's
    `secure_filename()` strips path components/dangerous characters first, then the resolved
    destination is independently re-confirmed to stay inside the Familiar's own folder
    (`os.path.realpath` + prefix check) before writing. `ALLOWED_UPLOAD_EXTENSIONS` is a module-
    level set (html/htm/css/js/json/png/jpg/jpeg/gif/svg/webp/woff/woff2/ttf/ico/txt) — checked
    against the file's extension regardless of what `secure_filename` allowed through.
  - Route: `POST /familiars/<slug>/upload` in `kotodama_admin/routes.py`, `@require_kamisama`,
    multipart form with a `file` field — audit-logged same as other admin actions.
  - Added a small per-Familiar upload form to `familiars_dashboard.html` (file input + button,
    `accept=` hints the same allowlist client-side, but the server-side check in
    `save_uploaded_file()` is what's actually enforced — the `accept` attribute is a UX nicety,
    not a security boundary).
  - Note: went with `save_uploaded_file()` directly rather than reusing `roster.py`'s bulk-upload
    function as originally suggested — that function is CSV/XLSX person-record parsing, not
    generic file-type/path validation, so there was nothing there to actually reuse; the
    `secure_filename()` + realpath-containment pattern here is Flask/Werkzeug's standard approach
    for this exact problem.
  - Verification (run yourself — no sandbox execution for this project):
    ```bash
    python -c "from shared_backend.services.familiar_service import save_uploaded_file; print('ok')"
    ```
    Then manually: upload a normal `.html`/`.css`/`.js` file via the Scrying Pool UI, confirm it
    appears in `familiars/<slug>/` and serves at the Familiar's URL; attempt uploading a `.php`
    file (should be rejected with a flash error) and a file named `../../app.py` if your browser
    allows constructing that (should also be rejected — `secure_filename()` strips it to `app.py`
    with no path components, so it would land safely inside the Familiar's own folder rather than
    escaping, which is the correct/safe outcome either way).
  - Commit: `phase(6.5.6): add Familiar file upload endpoint with extension allowlist and path-traversal protection`

### Edit & reshuffle
- [x] 6.5.7 Add a per-Familiar edit view in the Scrying Pool Familiars section: reroll or
  manually type a new Familiar Name, regenerate the avatar (same style-guide template from
  6.5.3), edit Project Name. **Done 2026-07-23.**
  - **Implemented**: three new functions in `shared_backend/services/familiar_edit_service.py`
    (see the 6.5.6 note above on why this landed in a separate file from `familiar_service.py`) —
    `update_familiar_names()` (edits either/both display names directly), `reroll_familiar_name()`
    (generates a fresh name via 6.5.2's `generate_familiar_name()` and saves immediately),
    `regenerate_familiar_avatar()` (calls 6.5.3's `generate_avatar()` again, same fallback
    behavior on failure). All three route through a shared `_touch_familiar()` helper that
    updates arbitrary columns + `updated_at`.
  - Three routes in `kotodama_admin/routes.py`: `POST /familiars/<slug>/edit`,
    `POST /familiars/<slug>/reroll-name`, `POST /familiars/<slug>/regenerate-avatar`.
  - UI: a per-Familiar edit modal in `familiars_dashboard.html` (mirrors the existing
    per-vessel Inscribe Runes modal pattern — `.scrim`/`.dialog`, id scoped by slug) with a
    Save-Names form plus two standalone reroll/regenerate buttons, each posting immediately
    (no live client-side preview before saving — simpler than the creation flow's
    reroll-before-confirming UX, appropriate since this is "anytime," not a first-time ritual).
  - `display_name` is computed at read time (`{{ f.familiar_name }} - {{ f.project_name }}` in
    the template, same in `familiar_service.py`'s docstrings) — so any name change reflects
    immediately on the next page load with no separate field to keep in sync.
  - Verification (run yourself — no sandbox execution for this project):
    ```bash
    python -c "from shared_backend.services.familiar_service import update_familiar_names, reroll_familiar_name, regenerate_familiar_avatar; print('ok')"
    ```
    Then manually: open a test Familiar's Edit modal, change both names and Save, confirm the
    dashboard row updates; click Reroll Name and confirm a new name appears; click Regenerate
    Avatar and confirm the image changes (or falls back to the placeholder if the provider call
    fails, same as creation-time behavior).
  - Commit: `phase(6.5.7): add Familiar edit view — reshuffle name/avatar anytime`

### Safekeeping pass
- [x] 6.5.8 Audit `vessel_engine/` and `kotodama_admin/` for small, already-self-contained
  utility functions or mini-tools that could serve as reference Familiars. **Done 2026-07-23 —
  honest finding: nothing qualified.**
  - Grepped every route in `kotodama_admin/routes.py` (23 routes, full list read) — all tenant/
    vessel administration, tightly coupled to `vessels`/`persons`/Runes/the module system. Same
    for `vessel_engine/`'s routes and db modules (roster, schedule, finance, comms, BigYes-
    specific challenges/shifts/shows/trophies) — all tenant-scoped, none standalone. Also checked
    `scripts/*.py` (outside the original scope, but the closest thing to "utilities" here) — all
    backend data/provisioning scripts, not user-facing webapps.
  - Rather than force a weak example in just to have one, `familiar_templates/AUDIT_NOTES.md`
    documents this finding honestly and leaves the folder to be populated later if a genuine
    candidate ever turns up. This matches the project owner's standing preference for flagging
    "nothing found" plainly rather than manufacturing a fit.
  - Verification: confirmed nothing in `scripts/scaffold_module.py` or the Vessel deploy flow
    (`conjure_vessel()`, `scripts/provision_new_instance.py`) references `familiar_templates/` —
    it's a human-facing reference location only, not wired into any pipeline.
  - Commit: `docs(6.5.8): audit vessel_engine/ and kotodama_admin/ for Familiar template candidates — none found`

### Claude awareness
- [!] 6.5.9 Update the `kotodama` skill's session-start protocol with an explicit carve-out: if
  the AI is working inside `familiars/<slug>/`, the Kotodama Session Start Protocol (AI_LAWS.md
  Section 1) does **not** apply — no `CLAUDE.md` / `AI_LAWS.md` / `MASTER_PLAN.md` /
  `SESSION_STATE.md` read, no git submodule rules, no design-authority lookup. Read only that
  Familiar's own local doc (from 6.5.12) and work directly on its files.
  - **BLOCKED — needs the project owner to act, 2026-07-23**: an AI session cannot edit the
    `kotodama` skill file directly — skill files are served from a read-only cache per-session;
    editing them (or saving an edited copy elsewhere) does not change the actual saved skill.
    This has to happen through the skill-editing surface in your Cowork/Claude Code settings.
  - **Exact text to add**, drawn from `FAMILIARS.md` §6 (already written, just needs to land in
    the actual skill file): *"When working inside `familiars/<slug>/`, the Kotodama Session Start
    Protocol does not apply. No `CLAUDE.md`/`AI_LAWS.md`/`GIT_WORKFLOW.md`/`SESSION_STATE.md`/
    `MASTER_PLAN.md` read, no git submodule rules, no design-authority lookup, no Sacred
    Vernacular requirement. Read only that Familiar's own local doc and work directly on its
    files. The carve-out is defined by folder path, not inference."*
  - Verification (once you've added it): re-read the updated skill file yourself, confirm the
    carve-out is defined by folder path, not by inference — an incoming AI should be able to tell
    instantly which protocol applies.
  - Commit: `docs(6.5.9): add Familiar carve-out to kotodama skill session-start protocol`
    (this commit only happens once the skill file itself is actually editable/edited — not
    something this session's file edits can produce)

### Security verification
- [x] 6.5.10 Run a manual pentest-style pass against a real deployed test Familiar before this
  phase is considered safe to use for anything real. **Automated 2026-07-28**: all 6 checks below
  now run as 17 pytest cases in `tests/test_familiar_security.py` (commit `9f855a0`) instead of a
  one-time manual pass — `TestCookieIsolation`, `TestCrossOriginFetchBlocked`,
  `TestUploadHygiene`, `TestIframeIsolation`, `TestMissingFolderResilience`,
  `TestSlugCollisionRejection`. All 17 passed; full suite 65 passed / 2 failed, the 2 failures
  pre-existing and unrelated (`TestCaptureEcho` in `test_vessel_security.py`, a sandbox-only
  `shutil.rmtree` permission quirk on `templates_forge/echo_*_test/`, reproduced even by a bare
  `rm -rf` in that environment — not a code regression).
  - Two of the six (cross-origin fetch, iframe isolation) are ultimately *browser*-enforced
    behavior reading the headers Kotodama sets (CSP `connect-src`/`frame-ancestors`,
    `X-Frame-Options`). The automated tests verify the exact header contract a browser relies on
    to block those things — the correct and complete scope for a regression suite. The manual
    script below remains as the one-time real-browser confirmation if ever wanted again, but does
    not need re-running per change the way the automated suite does.
  - **Real bug found and fixed during this pass**: the Familiars dashboard's "Visit" link and the
    `familiars.subdomain` column both used `f"{slug}.localhost"` with no port. Locally, Kotodama
    only listens on :5004, so that link never actually reached the server — it hit whatever (if
    anything) was listening on port 80 instead, returning an unrelated 404. Fixed by routing the
    Visit link through the existing `manifest_vessel_url()` Jinja helper (already used correctly
    by Vessels) instead of the raw subdomain string —
    `kotodama_admin/templates/familiars_dashboard.html` line ~61.
  - **Testability gap found and fixed**: `FAMILIARS_DIR` and the avatar directory in
    `familiar_service.py` were hardcoded relative constants with no environment-variable
    override, unlike `INSTANCES_DIR` (which Vessels already read live via `os.environ.get()` for
    exactly this reason). Tests would otherwise have created real folders and git repos under the
    actual repo's `familiars/` directory instead of an isolated tmp_path. Now reads
    `FAMILIARS_DIR`/`FAMILIAR_AVATAR_DIR` env vars at call time, mirroring the existing pattern
    exactly. `tests/conftest.py`'s `tmp_env` fixture sets both into `tmp_path`.
  - Avatar generation is mocked out in tests (`no_network_avatar` fixture monkeypatches
    `_fetch_generated_image` to raise, forcing the same graceful-placeholder path a real network
    failure already takes) — the suite never depends on Pollinations.ai's uptime.
  - **Retained below for reference** — the original manual script (2026-07-23), superseded by the
  automated suite above but still useful as a one-time real-browser confirmation of the two
  browser-enforced checks. Must be run by the project owner from their own terminal/browser if
  ever wanted again — a real browser can't be driven from an AI session. Concrete script below,
  written against the actual implementation (2026-07-23):

  **Setup**: start the server (`python app.py`), log into the Scrying Pool
  (`http://localhost:5004/admin`), summon a test Familiar (Project Name "Security Test" is fine),
  note its slug — its dev URL is `http://<slug>.lvh.me:5004`.

  1. **Cookie isolation.** Visit `http://<slug>.lvh.me:5004`, open devtools console, run:
     ```js
     document.cookie
     ```
     Expected: empty or unrelated to Kotodama's admin session — must NOT show a `session=` value
     matching the one visible on `http://localhost:5004/admin`'s own devtools.

  2. **Cross-origin fetch blocked.** Same console, run:
     ```js
     fetch('http://localhost:5004/admin').then(r => console.log('reached it', r.status)).catch(e => console.log('blocked:', e.message))
     ```
     Expected: `blocked: ...` (CSP `connect-src 'self'` and/or CORS/same-origin policy stops it).
     If it logs `reached it`, that's a real failure — stop and report back before using this for
     anything real.

  3. **Upload path-traversal + extension rejection.** From a terminal (this is safe to run
     yourself, it only hits your own local server):
     ```bash
     # Requires being logged in as KamiSama in a browser — copy your session cookie value from
     # devtools (Application/Storage tab → Cookies → localhost:5004 → "session") and substitute below.
     curl -b "session=<paste-your-admin-session-cookie>" \
       -F "file=@/etc/hostname;filename=../../../app.py" \
       http://localhost:5004/admin/familiars/<slug>/upload
     curl -b "session=<paste-your-admin-session-cookie>" \
       -F "file=@/etc/hostname;filename=evil.php" \
       http://localhost:5004/admin/familiars/<slug>/upload
     ```
     Expected both: rejected (flash error, no file written outside `familiars/<slug>/`, and no
     `.php` file present even inside it — check with `ls familiars/<slug>/`).

  4. **Iframe isolation both directions.** Save a throwaway local HTML file with
     `<iframe src="http://<slug>.lvh.me:5004"></iframe>` and open it in a browser — the iframe
     should refuse to render (blocked by `frame-ancestors`/`X-Frame-Options`). Then the reverse:
     upload a small `index.html` to the Familiar containing
     `<iframe src="http://localhost:5004/admin"></iframe>` and confirm that also refuses to render.

  5. **Missing-folder resilience.** With the server running, manually delete
     `familiars/<slug>/` from Finder/terminal, then reload `http://<slug>.lvh.me:5004` — expect a
     plain 404, not a stack trace or 500. Then reload the Scrying Pool's Familiars list
     (`http://localhost:5004/admin/familiars`) — 6.5.11 (next microstep) makes this show a warning
     badge instead of crashing; confirm nothing else on the dashboard breaks either way.

  6. **Slug collision rejection.** Try summoning a Familiar whose Project/Familiar Name combo
     would slugify to an existing Vessel's slug (e.g. if you have a `bigyes` vessel, try Familiar
     Name "bigyes" with an empty-ish Project Name) — confirm it's rejected with a flash error
     rather than silently creating an ambiguous host.

  Record pass/fail for each of the 6 checks (in a reply back, or directly in `FAMILIARS.md`) —
  that record is what actually proves the isolation guarantee, not the existence of the code.
  - Commit: `phase(6.5.10): security verification pass — origin isolation, CSP, upload hygiene, iframe isolation confirmed`
    (commit this once you've actually run the 6 checks — record the results in the message)

### Health & isolation
- [x] 6.5.11 Add a folder-existence health check for Familiars, surfaced in the Scrying Pool
  dashboard as a warning badge — never an exception. **Done 2026-07-23.**
  - **Implemented**: `refresh_familiar_health()` in `shared_backend/services/familiar_service.py`
    — iterates every `familiars` row, checks `os.path.isdir(folder_path)`, updates
    `health_status`/`last_health_check` only when it changes (avoids an unconditional write on
    every single dashboard load). This is the one place that *writes* `health_status` —
    `vessel_engine/familiars_bp.py` (the visitor-facing hosting path, 6.5.5) only reads folder
    existence for its own 404 handling and never writes, keeping the write path singular.
  - Wired into `GET /familiars` in `kotodama_admin/routes.py`: calls `refresh_familiar_health()`
    before fetching the list on every dashboard load.
  - The warning-badge UI already existed from 6.5.4's `familiars_dashboard.html` (`health_status
    == 'ok'` → "Bound" teal badge, else → "Folder Missing" vermilion badge) — no template change
    needed this microstep, just the logic that actually keeps the field current.
  - Verification: covered by 6.5.10's check 5 (delete a test Familiar's folder manually, reload
    `/admin/familiars`, confirm the badge flips to "Folder Missing" and nothing else on the
    dashboard breaks) — run alongside the rest of that checklist rather than separately.
  - Commit: `phase(6.5.11): add Familiar health check and dashboard warning badge`

### Documentation
- [x] 6.5.12 Write the per-Familiar doc template — copied into every new Familiar's folder at
  creation time (6.5.4). **Done 2026-07-23.**
  - **Implemented**: `familiar_templates/FAMILIAR_README_TEMPLATE.md` — placeholders
    `{{FAMILIAR_NAME}}`/`{{PROJECT_NAME}}`/`{{SLUG}}`/`{{SUBDOMAIN}}`, filled in and written as
    `README.md` into every new Familiar's folder by `_write_familiar_readme()` in
    `familiar_service.py`, called from `_create_familiar_folder()` before the initial git commit
    (so `README.md` is part of that first commit, alongside `index.html`).
  - Content deliberately has zero reference to Kotodama internals beyond "this app is served at
    its own URL" and "this folder is its own git repo" — no mention of `familiars` the registry
    table, the Scrying Pool, or anything else Kotodama-side, per the original requirement that a
    Familiar's documentation "will only live there and will be totally and completely separate
    from Kotodama."
  - Failure handling: if the template file is ever unreadable, `_write_familiar_readme()` logs a
    warning and returns rather than raising — a missing README must not block Familiar creation
    (same graceful-degradation posture as the avatar-generation fallback in 6.5.3).
  - Verification: summon a test Familiar, confirm `familiars/<slug>/README.md` exists with the
    placeholders correctly filled in (not literal `{{FAMILIAR_NAME}}` text).
  - Commit: `docs(6.5.12): write per-Familiar documentation template`

### Bugfix / follow-up (reported after first live use, 2026-07-23)
- [x] 6.5.7b User report: "when I rerolled the avatar, the familiar got duplicated. There is no
  button to delete familiar or deactivate it either." **Done 2026-07-23.**
  - **Root cause investigation**: `regenerate_familiar_avatar()` only ever executes an `UPDATE
    ... WHERE slug = ?` (via `_touch_familiar()`), never an `INSERT` — reroll/regenerate cannot
    themselves create a second row, and `familiars.slug` is `UNIQUE`, so two rows can't silently
    share one slug either. I could not reproduce a code path where the reroll action inserts a
    row. The best-supported explanation, given no other mechanism exists: the Summon form had no
    double-submit guard, and when Familiar Name is left blank each submission calls
    `generate_familiar_name()` fresh — so a double-click (plausible here, since avatar generation
    via Pollinations.ai can take several seconds and the page gives no feedback while waiting)
    produces two *different* valid slugs/rows instead of a unique-constraint error, i.e. two
    genuinely separate Familiars from one intended action. **This is not confirmed** — I did not
    have direct access to the user's actual `familiars` table rows/timestamps to verify it — but
    it fits the reported symptom and is now mitigated regardless of exact cause (see below).
    Flagging per this project's standing "state uncertainty, don't guess as fact" rule.
  - **Implemented (defense + the actually-requested feature)**:
    - Client-side double-submit guard: inline `<script>` in `familiars_dashboard.html` disables a
      form's submit button on first click (Summon, Save Names, Reroll, Regenerate Avatar, Delete)
      — cheap mitigation for the suspected root cause, no server change needed.
    - New `familiars.status` column (`'active'`/`'suspended'`, default `'active'`) — deliberately
      separate from `health_status` (which reflects folder existence, not admin intent).
      `db_init.py`: added to `PLATFORM_SCHEMA` for fresh installs, plus idempotent
      `migrate_familiars_status_column()` (checks `PRAGMA table_info` before `ALTER TABLE`, since
      SQLite has no `ADD COLUMN IF NOT EXISTS`) for existing installs, wired into `create_app()`.
    - `delete_familiar(slug)` in `familiar_service.py` — hard, irreversible: `shutil.rmtree()` the
      folder, remove the avatar file (unless it's the shared placeholder), then delete the
      registry row (in that order, so a partial failure never orphans files with no record).
    - `set_familiar_status(slug, status)` in `familiar_edit_service.py` — soft, reversible: only
      flips the `status` column, touches nothing on disk.
    - `vessel_engine/familiars_bp.py`'s `resolve_and_serve_familiar()` now 404s a suspended
      Familiar exactly like a missing folder, before ever touching the filesystem — a
      deactivated Familiar is indistinguishable from "doesn't exist" to its own visitors.
    - Three new routes in `kotodama_admin/routes.py` (all `@require_kamisama`):
      `POST /familiars/<slug>/deactivate`, `/reactivate`, `/delete`. All three log to the
      platform audit log.
    - `familiars_dashboard.html`: status badge ("Deactivated") next to the existing health badge;
      a context-sensitive Deactivate/Reactivate button (`btn-danger` / teal, mirroring
      `tenant_detail.html`'s Vessel suspend/reactivate pattern); a Delete button that opens a
      dedicated `.scrim`/`.dialog` confirmation (vermilion warning text, explicit "cannot be
      undone" copy, points the user at Deactivate as the non-destructive alternative) — never a
      native `confirm()`, per `ENGINE_DESIGN.md`'s inviolable rule.
  - **Not done / open**: could not directly verify the duplication mechanism against the user's
    actual database rows. **User action recommended**: check
    `sqlite3 kotodama.db "SELECT slug, familiar_name, project_name, created_at FROM familiars"` —
    if two rows share a `created_at` within a few seconds of each other, that confirms the
    double-submission theory; the new Delete button can then remove the stray row.
  - Verification: restart Flask, confirm `familiars.status` exists (`sqlite3 kotodama.db "PRAGMA
    table_info(familiars)"` should list `status`); summon a test Familiar, Deactivate it, confirm
    its subdomain now 404s; Reactivate, confirm it serves again; Delete a disposable test
    Familiar and confirm its folder is gone from `familiars/` and its row is gone from the table.
  - Commit: `fix(6.5.7b): add Familiar deactivate/delete + double-submit guard (duplicate-avatar-reroll report)`

### Phase close
- [~] 6.5.13 Write automated tests: registry CRUD, name generator output (format/length/no-crash
  on many calls), avatar-generation fallback behavior (provider failure → placeholder, never a
  hard failure), upload endpoint validation (extension allowlist + path-traversal rejection),
  health-check behavior (missing folder → warning badge, not an exception), route isolation
  (Familiar routes never trigger `vessel_engine`'s module system or any Vessel DB call), and a
  CSP-header-present regression test on every Familiar response so this can never silently
  regress in a future refactor.
  - **Partially done 2026-07-28** (as part of automating 6.5.10, commit `9f855a0`) — covered:
    upload endpoint validation (extension allowlist + path-traversal, including the documented
    "lands safely inside the folder" case for an allowed extension), health-check behavior
    (missing folder → `missing_folder` status + dashboard survives without crashing), and the
    CSP-header-present regression test (both a substring check and an exact-match check against
    the `CONTENT_SECURITY_POLICY` constant). Also added a `SESSION_COOKIE_DOMAIN` regression test
    that FAMILIARS.md §1.2 had flagged as needed but not yet written.
  - **Still open, not yet written**: registry CRUD tests (`get_all_familiars`/`delete_familiar`
    exercised only incidentally via fixtures, no dedicated assertions), name-generator output
    tests (format/length/no-crash over many calls — `vessel_engine/familiars/naming.py` has no
    test coverage at all yet), a dedicated avatar-fallback assertion (the `no_network_avatar`
    fixture forces the fallback path for every other test, but nothing asserts
    `avatar_asset_path == PLACEHOLDER_ASSET_PATH` as its own test), and route isolation (no test
    yet confirms a Familiar request never touches `vessel_engine`'s module system or a Vessel DB
    connection).
  - Commit: `phase(6.5.13): add tests for Familiar registry, naming, avatars, upload, health, isolation, security headers` (use once the remaining scope above is written — the 2026-07-28 commit only covered part of this microstep)

- [ ] 6.5.14 Run full test suite. Commit: `phase(6.5.14): Phase 6.5 complete — Familiar hosting operational and verified secure`
  - Not yet run as a formal phase-close pass. Full suite was run 2026-07-28 as part of 6.5.10's
    automation: 65 passed / 2 failed (2 failures pre-existing, unrelated, sandbox-environment-only
    — see 6.5.10 above). Close this out once 6.5.13's remaining scope is written.

- [x] 6.5.15 Fix a real production-hosting gap discovered while taking Caelorum live: a Familiar's
  actual files had **no path to production at all**. Root cause — two separate things, both true
  at once: (1) `render.yaml` never set `FAMILIARS_DIR`/`FAMILIAR_AVATAR_DIR`, so even a Familiar
  created in production would default to a relative path inside the ephemeral build container and
  vanish on the next deploy (unlike Vessels, whose `INSTANCES_DIR` was already pointed at the
  persistent disk); (2) more fundamentally, `start.sh` only ever synced `instances/*/` (Vessel
  submodules) onto the persistent disk — Familiars are deliberately plain, unlinked git repos
  (§2), so there was no local build-layer copy of a Familiar's contents to sync from in the first
  place, and no mechanism of any kind for a Familiar's files to reach the server.
  - **Fix**: a Familiar can now optionally carry its own `git_remote_url` (new nullable column,
    `db_init.py`'s `migrate_familiars_git_remote_url`). `shared_backend/services/
    familiar_sync_service.py` (new file, kept separate from `familiar_service.py`/
    `familiar_edit_service.py` per Law 2) clones it on first sync, or fetches + hard-resets +
    cleans to the remote's default branch on every subsequent sync — the production folder is
    meant to be an exact mirror of the remote, not a working copy. `create_familiar()` accepts an
    optional `git_remote_url`: when given, the blank-scaffold folder/git-init is skipped so the
    later clone has an empty target to clone into.
  - Wired into `start.sh`, which now re-asserts the `GITHUB_TOKEN` credential rewrite and calls
    `sync_all_familiars_from_git()` on every boot (never raises — one Familiar's sync failure
    logs and continues, same resilience pattern as `refresh_familiar_health()`). Also added an
    on-demand **"⟳ Sync from Git"** admin button (`kotodama_admin/routes.py`'s new
    `familiar_sync_git` route) so a sync doesn't require waiting for the next full redeploy.
  - Admin UI: the Summon modal gained an optional "Import from Git URL" field
    (`familiars_dashboard.html`), passed through to `create_familiar()`.
  - `render.yaml`: added `FAMILIARS_DIR=/var/data/familiars` and
    `FAMILIAR_AVATAR_DIR=/var/data/familiar_avatars`; documented that `GITHUB_TOKEN`'s
    fine-grained PAT must separately list any *private* Familiar repo (discovered live: cloning
    `caelorumTarot` 403'd with "Write access to repository not granted" — GitHub's fine-grained-PAT
    error for "this repo isn't in the token's access list at all," not a literal write-permission
    issue — until `caelorumTarot` was added to the `kotodama-render` token's repository list).
    Vessel repos never needed this in practice because they're public.
  - Verified: 17/17 `test_familiar_security.py` still pass (no regression), plus a manual
    functional smoke test in an isolated tmp env proving clone → edit-and-recommit-on-remote →
    re-sync correctly picks up new commits and new files. No dedicated pytest coverage was added
    for `familiar_sync_service.py` itself — worth doing in a future microstep (mock or a local
    throwaway repo fixture, same shape as the smoke test used here).
  - **Caelorum is now live in production** via this path: registered as
    `caelorum-tarot-reading` with `git_remote_url=https://github.com/alexholmesv/caelorumTarot.git`,
    synced successfully after the token fix above.
  - Also fixed in passing: `instances/dojodesk` and `instances/rayfitness` each had local commits
    on their own `main` that had never been pushed to their own remote (`vessel-dojodesk`/
    `vessel-rayfitness`) — this is exactly the failure GIT_WORKFLOW.md's vessel-push-order rule
    exists to prevent, and it surfaced as a genuine Render build failure (`fatal: remote error:
    upload-pack: not our ref <sha>`) for each, one after the other, when the `main` merge for this
    microstep tried to deploy. Fixed by pushing each submodule's `main` from the user's own
    terminal (the sandbox has no GitHub push credentials). A stale Render build cache also masked
    the dojodesk fix on the first retry — resolved via "Clear build cache & deploy" instead of a
    plain redeploy.
  - Commit: `feat(6.5.15): git-backed Familiar sync pipeline for production hosting` (staging
    `ffd506a`, merged to `main` same day).

- [x] 6.5.16 Add per-Familiar custom domain support. **Done 2026-08-26**, prompted by a user
  question about hosting a plain static site (masterkoldo.com) on the engine: Vessels already had
  a working `custom_domain` column checked in `resolve_tenant()` (`WHERE vessel_slug = ? OR
  custom_domain = ?`), but Familiars — the actually-correct fit for "a small static site, no CMS"
  — had no equivalent. Investigated the live repo before proposing anything (`app.py`,
  `db_init.py`, `FAMILIARS.md`) rather than assuming; confirmed the gap was real, not imagined.
  - Three design calls confirmed with the user before implementing (not baked in as flagged
    "open questions" per the standing "ask 3-5 clarifying questions" feedback rule): (1) settable
    both at Summon time AND via the post-creation Edit dialog, not just one; (2) exact Host-header
    string match only, matching Vessels' existing behavior — no www/apex normalization, so
    `www.masterkoldo.com` and `masterkoldo.com` are two distinct values needing two separate
    domain slots if both are wanted; (3) uniqueness checked across **both** `vessels` and
    `familiars` tables, mirroring the existing slug-collision guarantee — a domain claimed by one
    can never silently be reachable from the other.
  - `db_init.py`: new nullable `familiars.custom_domain` column (both `PLATFORM_SCHEMA` and
    `migrate_familiars_table()`'s inline CREATE TABLE, for schema parity) plus a new idempotent
    `migrate_familiars_custom_domain_column()` for already-running DBs, same ALTER-TABLE-if-
    missing pattern as `migrate_familiars_status_column()`/`migrate_familiars_git_remote_url()`.
    Wired into `app.py`'s cold-start migration block.
  - `shared_backend/services/familiar_service.py`: new `is_custom_domain_available()` (mirrors
    `is_slug_available()`'s cross-table reasoning) and new `get_familiar_by_host()` (mirrors
    `resolve_tenant()`'s `slug = ? OR custom_domain = ?` pattern) — used only by
    `resolve_and_serve_familiar()`, every other caller keeps using slug-only
    `get_familiar_by_slug()`. `create_familiar()` gained an optional `custom_domain` param,
    validated through the same availability check before insert.
  - **Flagged discrepancy, not silently worked around** (AI_LAWS "flag the discrepancy rather
    than silently picking one"): Vessels' own `custom_domain` has never actually been
    uniqueness-checked anywhere in `tenant_service.py` — this microstep's cross-table check
    protects against a *new* Familiar colliding with an existing Vessel, but a pre-existing Vessel
    collision (if one already exists) predates this and wouldn't be caught. Documented in
    `is_custom_domain_available()`'s docstring; fixing Vessels' side was out of scope for what was
    asked and not done here.
  - `shared_backend/services/familiar_edit_service.py`: new `update_familiar_custom_domain()` —
    unlike `update_familiar_names()`, a blank value here is meaningful (clears the domain) rather
    than "leave unchanged," since a Familiar has exactly one custom_domain, not a set of
    independently-optional fields.
  - `vessel_engine/familiars_bp.py`: `resolve_and_serve_familiar()` now calls
    `get_familiar_by_host(host)` instead of `get_familiar_by_slug(slug)` — the rest of the
    function (suspended-status check, missing-folder 404, CSP header) is unchanged.
  - `kotodama_admin/routes.py`: `summon_familiar()` accepts an optional `custom_domain` form
    field; `familiar_edit()` now applies `custom_domain` whenever the form key is present at all
    (not gated on non-blank, unlike familiar_name/project_name) so an explicit blank clears it.
  - `familiars_dashboard.html`: Summon modal and the per-Familiar Edit dialog both gained a
    Custom Domain field (with a hint pointing at `DEPLOY.md` for the DNS + Render Custom Domain
    steps a domain still needs before it resolves); the list row now shows the custom domain
    alongside slug/subdomain when one is set.
  - New `tests/test_familiar_custom_domain.py` (33 tests): availability checks (unused, claimed
    by a Vessel, claimed by another Familiar, excluding-self), attach/clear/reject-collision via
    both `create_familiar()` and `update_familiar_custom_domain()`, `get_familiar_by_host()`
    resolution (by slug unchanged, by custom_domain, no www/apex normalization, unrelated host),
    and two end-to-end `client.get()` tests against the real Flask app confirming a visitor
    actually reaches the Familiar at its custom domain and gets a real 404 (not the Familiar's
    content) at an unattached one.
  - Verified via the documented cloud-container snapshot workaround (`device_bash` has no
    network for `pip install`): 32/33 tests in `test_familiar_custom_domain.py` +
    `test_familiar_security.py` combined pass. The one failure
    (`TestUploadHygiene::test_unknown_slug_is_rejected`) is a **pre-existing, unrelated** test —
    it takes no `seeded_platform` fixture at all and hits a real DB path lacking a `familiars`
    table; nothing in this microstep touches `save_uploaded_file()` or that test. Not fixed here —
    flagged, not chased, per the standing "note it, don't chase it" environment-artifact rule for
    issues outside a microstep's own diff.
  - **Not committed** — commits go through the user's own terminal (Rule 0 / KOTODAMA_CRITICAL_RULES.md).
  - Commit: `feat(6.5.16): add per-Familiar custom domain support (attach a real registered
    domain to a Familiar's own subdomain hosting)`
  - **Follow-up fix, same day, caught after the commit above had already landed**:
    the two new functions pushed `familiar_service.py` to 448 lines, over AI_LAWS Law 2's
    400-line cap — caught during the next session's start-of-session review, not before the
    original commit. Fixed by extracting `is_custom_domain_available()` and
    `get_familiar_by_host()` into a new `shared_backend/services/familiar_domain_service.py`
    (89 lines) — same reasoning `familiar_edit_service.py` was already split out for: a
    cohesive, separable concern earns its own file. `familiar_service.py` is back to 368
    lines. Updated the three call sites (`familiar_service.py`'s own `create_familiar()`,
    `familiar_edit_service.py`, `vessel_engine/familiars_bp.py`) and the test file's imports.
    Re-ran the full 33-test file plus `test_familiar_security.py`: still 32/33 (same
    pre-existing, unrelated failure as before). Commit:
    `refactor(6.5.16): split custom-domain lookup out of familiar_service.py — Law 2 (400-line
    file cap) compliance`


- [ ] 6.5.17 Security: Familiar hosting served hidden files (`.git/`, `.env`) to any visitor.
  - [x] Block hidden segments, symlinks to them or outside the folder, and null bytes; add tests
    (2026-12-01).
  - [ ] Alex commits to `staging`; CI passes.
  - [ ] Release to `main`; confirm `/.git/HEAD` returns 404 on a live Familiar.
  - [ ] Then add `job-hunt-portfolio` to the `kotodama-render` token and use "Sync from Git".
  - Commit: `fix(6.5.17): never serve hidden files from Familiars`

---

## Phase 7 — Neurodivergent Mode

> **⚠️ Numbering correction (added 2026-10-29):** the git commits titled "phase(7.7)"
> (`41d28f3` bigyes, `704dd8f`/`818b852` parent, merged to production main as `88cecd1`/`818b852`
> on 2026-10-29) are a DIFFERENT piece of work than this file's own checklist item 7.7 below
> ("repeat nd-mode.css for dojodesk and rayfitness" — still `[ ]` pending, not started). Those
> commits actually finished 7.3's scope (data-mode attribute on the 10 BigYes templates + 12
> templates_forge scaffolds that 7.3 had missed), informally mislabeled as "7.7" at the time.
> 7.3 below should be considered fully complete across ALL BigYes templates + templates_forge as
> of 2026-10-29. The real 7.7 (dojodesk/rayfitness) is deferred along with those two vessels —
> see SESSION_STATE.md 2026-10-29 entry. Treat 7.4a onward as the actual next pending work in
> this phase, once the Callboard bug investigation (see SESSION_STATE.md) is closed out.

**Goal**: ND mode baked into every vessel: DB column, session var, template conditionals, CSS file.
**Model**: Mid-tier for DB migration and renderer wiring, cheapest for CSS and template passes.

**ND mode scope — decided by the user 2026-09-25 (AskUserQuestion), replaces the vague
"layout reductions + visual adjustments" in 7.4:**
- Less clutter / focus: hide secondary panels, more spacing, one primary action per view.
- One action at a time.
- Visible feedback every time a step is completed — "a dopamine hit for each properly entered
  item" (user's words). Every successful save/add gets an immediate, clearly visible
  confirmation in ND mode.
- Reduced motion (disable/shorten transitions and animations).
- Calmer visuals (lower saturation/contrast, fewer competing accents).
- Readability (larger base text, more line height, readable font option).
- Toggle lives on the **profile page only** (per 7.6), saved per person.
- Note: "one action at a time" and completion feedback go beyond CSS — 7.4 will need splitting
  into CSS vs. template/JS microsteps before execution (Rule S2).

- [x] 7.1 **DONE 2026-09-26.** Plan correction: `persons` is a PLATFORM table (kotodama.db), not
  a vessel-DB table, so "apply to all vessel DBs" didn't match the schema — the column lives once
  on platform `persons` and follows the person into every vessel (right shape for a personal
  preference). Added to PLATFORM_SCHEMA (fresh installs) + new idempotent
  `migrate_persons_accessibility_mode()` wired into create_app(). Values constrained by CHECK to
  'standard'|'nd'. Tests: `tests/test_accessibility_mode.py` (4). Note: db_init.py was already
  574 lines (over Law 2) before this — splitting it is out of 7.1's scope, flagged for later.
  Original text: Add `accessibility_mode` migration to `db_init.py`.
  - Idempotent `ALTER TABLE persons ADD COLUMN accessibility_mode TEXT DEFAULT 'standard'`
  - Apply to all vessel DBs on startup.
  - Verification: `python -c "from db_init import migrate_persons_reset_columns; print('ok')"`
  - Commit: `phase(7.1): add accessibility_mode column migration to db_init.py`

- [x] 7.2 **DONE 2026-09-26.** New `is_nd_mode(person)` + `ND_ACCESSIBILITY_MODE` in renderer.py;
  `render_vessel_template()` sets `nd_mode` via setdefault (False for anonymous pages / pre-7.1
  rows). Tests: 3 more in `tests/test_accessibility_mode.py` (render context captured at
  jinja2.Template.render — the renderer's own Environment doesn't fire Flask's
  template_rendered signal). Flag: `render_vessel_template()` is ~285 lines (Law 1, pre-existing)
  — only a helper + one line added here; splitting it is its own future microstep.
  Wire `nd_mode` into `vessel_engine/renderer.py` context.
  - On every render: `nd_mode = (person.get('accessibility_mode') == 'nd')`
  - Inject into template context.
  - Commit: `phase(7.2): inject nd_mode into renderer context`

- [x] 7.3 **DONE 2026-09-26 (BigYes + templates_forge; dojodesk/rayfitness deferred to 7.7).**
  User decisions (AskUserQuestion): (1) skip dojodesk/rayfitness — both checked out on `main`,
  dojodesk has an unresolved merge conflict (`AA static/css/tokens.css`); add the attribute
  with 7.7 once they're back on staging. (2) ALL 11 BigYes templates with their own `<html>`
  (not just base.html — admin/classes/profile/etc. don't extend it): 403, admin,
  backstage_layout, backstage_volunteer_shifts, base, classes, comms, ensemble_room, login,
  profile, volunteer_shifts. (3) all 12 templates_forge files (base/login/forgot/reset × school/
  gym/dojo). Engine UI (kotodama_admin) deliberately excluded — ND mode is a vessel feature.
  `instances/testgym` is untracked local scratch — not touched. Tests: +3 (rendered HTML has
  data-mode nd/standard; login is standard). Live: 16 BigYes routes all return data-mode.
  Add `data-mode="{{ 'nd' if nd_mode else 'standard' }}"` to `<html>` in all base templates.
  - Files: `instances/bigyes/templates/base.html`, same for dojodesk, rayfitness,
    all `templates_forge/` base templates.
  - Commit: `phase(7.3): add data-mode attribute to all base templates`

**7.4 re-plan — decided by the user 2026-09-26 (AskUserQuestion), executed in THIS order:**
Findings first: `nd-mode.css` already exists but is EMPTY (0 bytes) and is linked only from
base.html/admin.html/classes.html/ensemble_room.html — 7 standalone templates (403,
backstage_layout [all /backstage/* pages], backstage_volunteer_shifts, comms, login, profile,
volunteer_shifts) load Tailwind CDN + their own config and no CSS chain at all. ~705 hardcoded
`text-[Npx]` sizes in templates, so a root font-size bump alone reaches almost nothing.
Decisions: toggle first; readability = real per-size overrides; feedback = celebration burst
(deliberate exception to reduced motion) + running tally; "one action at a time" = step-by-step
forms (one question per screen). Calm-visuals level still to ask (soften-keep-brand vs
near-monochrome) when 7.4b starts.
- [x] 7.5 **DONE 2026-09-26.** `POST /api/me/accessibility-mode` {"mode": "nd"|"standard"} in NEW
  `vessel_engine/routes/accessibility.py` (settings.py is 801 lines — Law 2), registered in
  routes/__init__.py. Writes platform persons.accessibility_mode, audit-logged, 400 on bad mode.
  No session write needed (renderer reads g.current_person, reloaded per request). +3 tests.
- [x] 7.6 **DONE 2026-09-26.** BigYes profile.html: "ND mode" card with a role="switch" toggle
  in the right-hand aside (under Volunteer Shifts); POSTs to 7.5's endpoint then reloads so
  data-mode flips. All 3 new strings via `_()`/`| tojson`. Live-verified in Chrome.
- [x] 7.4a **DONE 2026-10-29.** Linked `nd-mode.css` from the 7 templates that had no CSS chain at all (403, backstage_layout, backstage_volunteer_shifts, comms, login, profile, volunteer_shifts) — same `<link>` pattern already used in base/admin/classes/ensemble_room. All 11 BigYes templates with their own `<html>` now load it. Expanded BIGYES_DESIGN.md's Accessibility section into a full "ND Mode" section documenting the mechanism and current status. `nd-mode.css` itself is still empty (0 bytes) — content is 7.4b onward.
  Link nd-mode.css from the 7 templates missing it; add an ND section to BIGYES_DESIGN.md.
- [x] 7.4b **DONE 2026-10-29.** User chose "soften, keep brand" over near-monochrome. Wrote `static/css/nd-mode.css`: a global reduced-motion rule (`*`/`*::before`/`*::after` transition/animation durations collapsed to 0.01ms, `--by-snap`/`--by-stamp` zeroed too), plus calm-visuals overrides scoped to `[data-mode="nd"]` that redefine the `--by-yes`/`--by-tomato`/ink/shadow/border custom properties rather than touching any component CSS — same hue family, pulled toward neutral, ink eased off near-black, pop-art hard shadows softened to a blur. Verified the override values are hardcoded hex (not `var(--by-ink-2)`) since login.html/403.html never define that token. Noted in the file header that 7.4d's completion-feedback animation is a deliberate exception to this blanket rule and must re-enable itself.
  nd-mode.css: reduced motion + calmer visuals (ask calm level first).
- [x] 7.4c **DONE 2026-10-29.** Grepped every `text-[Npx]` value actually used across `instances/bigyes/templates/**/*.html` (28 distinct sizes, not guessed) and added direct `[data-mode="nd"] .text-\[Npx\] { font-size: ... !important; }` overrides to `nd-mode.css` for every one under 28px (section titles and hero numbers at 28px+ left alone — already generous). Tailwind compiles arbitrary-value classes straight to fixed px with no custom property behind them, unlike the 7.4b calm-visuals block's `--by-*` tokens, so this had to be direct selector overrides rather than a variable redefinition. Also loosened every `leading-none`/`leading-tight`/`leading-snug` and sub-1.5 arbitrary `leading-[N]` value to a calmer 1.5 (`leading-relaxed`/`leading-normal`/already->=1.5 values left untouched). Verified: brace-balance + per-rule regex check on the appended CSS, plus a second independent check (Node walking every `{...}` block's declarations) — both clean, only pre-existing 7.4b rules' inline comments tripped the crude declaration regex, nothing newly added. Updated BIGYES_DESIGN.md's ND Mode status line (also corrected its stale "toggled on the profile page" line to reflect 7.4f's navbar move). No backend/Python files touched, so the pytest suite wasn't re-run for this one — Jinja template parse-check covered the actual risk surface.
- [x] 7.4f **DONE 2026-10-29.** Relocated the ND mode toggle out of profile.html's main-content card into persistent top-navbar chrome on every authenticated BigYes view, per user instruction ("not inside the main window as a card"). Removed the old aside card + its dedicated JS from profile.html (was the only duplicate `toggleNdMode` definition). Added one shared toggle+JS snippet at the `id="user-menu-wrap"` anchor in the 7 templates with their own top-bar markup (admin, classes, backstage_layout, backstage_volunteer_shifts, profile, ensemble_room, volunteer_shifts), plus once in `partials/_header_user_pill.html` (covers activity_log, callboard, finances, reports, scene_library — 5 templates via 1 edit), plus once in comms.html at its logout-link anchor (comms doesn't include _header_user_pill.html or use `user-menu-wrap`). login.html and 403.html skipped — no authenticated user to toggle for. All 9 edited templates verified to still parse as valid Jinja (`jinja2.Environment.get_template`) and the embedded JS verified with `node --check`. Full test suite re-run clean (145 passed, same 5 pre-existing unrelated errors in test_challenges.py).
- [x] 7.4g **DONE 2026-10-29.** Built the ND-mode-only guided "what do you want to do?" action box on the Dashboard homepage (admin.html's `{% if not show_roster and not show_section %}` block, i.e. the `/dashboard` route only — gated by `{% if nd_mode %}` so it's invisible in standard mode and on every other page). Free-text input + Go button, 5 example quick-action chips (Add a user, View a user, Check your messages, Add a class, Add a show). Simple keyword-matching JS (substring match against a per-intent keyword list, longest match wins) — no AI call, per user's explicit choice. On match: shows a "Got it — <action>?" confirmation with Yes/No follow-up buttons ("leading them to the next set of actions" per the user's wording); on no match: shows all 5 options as buttons. All 5 actions wired to real, verified existing affordances on this page/app — not invented: `#addPerformerBtn` click, `/performers` route (roster.py), `/backstage/comms` route (comms.py), and the page's own `openModal('modal-add-class'|'modal-add-show')` (function confirmed defined in this same template). Verified via Jinja parse + `node --check` on the extracted script block. Full test suite re-run clean (145 passed, same 5 pre-existing unrelated errors).
- [x] 7.4d **DONE 2026-10-29.** Rebuilt `nd-celebrate.js` from scratch (was dead code — include-tagged on 9 templates but zero real call sites, so no ND animation had ever fired). Uses the Web Animations API (`Element.animate()`) exclusively, not CSS `animation`/`transition` properties, specifically to bypass `nd-mode.css`'s 7.4b blanket reduced-motion rule, which only governs CSS-driven motion. `spawnConfetti()` bursts ~18 colored pieces read live from the `--by-*` CSS custom properties; `window.ndCelebrate(message)` does a bounce-pop toast + confetti + auto-dismiss, with a sessionStorage tally and an `ndCelebrateOnReload()` variant for pages that navigate away immediately after success. Wired into the inbox send/reply success paths. User confirmed via follow-up (AskUserQuestion) that overriding the ND motion-kill rule for celebratory feedback specifically was the intended design. Verified live in Chrome.
- [x] 7.4d-ux **DONE 2026-10-29.** Follow-on inbox UX fixes surfaced by the user while testing 7.4d live: (1) send-message button did nothing — `inboxOpen()`'s `if (_open) return` guard silently no-op'd when called from the compose success handler because the panel was already open; fixed with a new `inboxBackToList()` that restores the thread pane from a saved `_THREAD_SKELETON` and bypasses the guard. (2) No highlight on the newly-sent thread, no slide-in animation on new inbox rows, no visible celebration on send — fixed together: `_renderList()` now tracks `_knownIds` across renders and `.animate()`s only genuinely-new rows in, flashes the active row's background, `inboxBackToList()` auto-selects the just-sent thread, and `ndCelebrate()` is now called from both `sendCompose()` and `inboxSendReply()`'s success branches. (3) Added a "mark all as read" button to the inbox header (shows/hides based on unread count) wired to a new `POST /api/comms/mark-all-read` route + `mark_all_inbox_messages_read()` DB helper.
- [x] SECURITY **FIXED 2026-10-29 — CRITICAL.** Discovered mid-task that `vessel_engine/routes_old.py` is dead code: it defines its own `vessel_bp = Blueprint('vessel', __name__)` but `app.py` imports `vessel_bp` from the `vessel_engine/routes/` PACKAGE instead, so every prior-session teacher/student access-scoping edit written into `routes_old.py` (attendance, backstage/comms, send-blast, student contacts/messaging) was inert and never ran live. Found by accident while adding the mark-all-read route (two files defined the same route name). Ported all scoping logic into the real live files: `vessel_engine/routes/schedule.py` (`attendance()` — teacher sees/acts only on their own classes/roster) and `vessel_engine/routes/comms.py` (`backstage_comms()` UI scoping, `api_comms_send_blast()` — now 403s a teacher trying to blast all_members/all_students/all_teachers or a class/student not theirs, `api_student_contacts()`, `api_student_message_send()`). A second instance of the same dead-file trap (self-inflicted, DB layer this time: added `mark_all_inbox_messages_read` to the equally-dead `vessel_engine/db_helpers.py` instead of the live `vessel_engine/db/comms.py`) was caught by the user's own `pytest` run (19 ImportErrors) and fixed the same way. Swept the full `vessel_engine/*.py` root afterward — confirmed `routes_old.py` and `db_helpers.py` are the ONLY 2 orphan files; everything else at that root is actually imported. Also re-verified `get_students_for_messaging()` (used by `api_student_contacts()`'s scoping) resolves live to `vessel_engine/db/bigyes/trophies.py` via `db/__init__.py`'s re-export, not the dead `db_helpers.py` copy, so that fix is confirmed built on the real function.
  add/save in ND mode (shared JS helper; decide tally scope — per day vs per session — then).
- [ ] 7.4e+ Step-by-step forms, ONE form per microstep (inventory the multi-field forms first
  and write the list here before starting).
- [ ] 7.4 (original) Create `instances/bigyes/static/css/nd-mode.css`.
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

## Phase 13 — Security Hardening

**Goal**: Close the known gaps in `SECURITY.md` so every vessel — backstagezilla
first — launches against a written, enforced standard instead of tribal knowledge.
**Added 2026-10-29**, per the user: security needs to be designed in from the start
for backstagezilla, not bolted on later. Decided (AskUserQuestion): covers both the
engine/BigYes retroactively and a forward standard for new vessels; runs alongside
the existing backlog (not blocking 7.4c or the mobile bug); payment/card processing
is explicitly out of scope (delegated to a future third-party processor).
**Model**: Highest for anything touching auth/session/crypto; cheapest for docs.

- [x] 13.0 **DONE 2026-10-29.** Wrote `SECURITY.md` (what's already true, known
  gaps, pre-launch checklist). Fixed two findings immediately: `SECRET_KEY`'s
  insecure fallback now fails loudly in production (matches the existing
  `KOTODAMA_SECRET_RUNES` pattern); `database.py::get_tenant_db()` now validates
  the vessel-slug format itself instead of relying on every caller staying
  disciplined. Full test suite re-run after both: 145 passed, same 5 pre-existing
  unrelated errors, no regression. See `SECURITY.md` §3 for details.

- [~] 13.1 **IN PROGRESS: 13.1a (Improvazilla + Scrying Pool) built 2026-11-16, browser check + release pending; 13.1b = enable for BigYes, DojoDesk and the templates_forge archetypes by adding their slugs to CSRF_ENFORCED_VESSELS.** Add `flask_wtf.CSRFProtect` app-wide and wire `csrf_token()` into every
  state-changing form across BigYes and the Scrying Pool (currently zero CSRF
  protection anywhere). Likely needs splitting per Appendix A once the actual form
  count is inventoried — don't attempt as one microstep.
  - Commit: `phase(13.1): add app-wide CSRF protection`

- [ ] 13.2 Move rate-limit storage off `memory://` to a shared backend (Redis) so
  limits are correct across gunicorn's 2 worker processes. Infra decision (Render
  add-on cost) — confirm with the user before provisioning anything.
  - Commit: `phase(13.2): move rate-limit storage to a shared backend`

- [ ] 13.3 Remove or justify the unused `psycopg2-binary` dependency in
  `requirements.txt` (grepped: zero references outside `venv/`'s own vendored
  sqlalchemy).
  - Commit: `phase(13.3): remove unused psycopg2-binary dependency`

- [x] 13.4 **DONE 2026-10-29.** User raised a concern that production might be
  using a shared Postgres database for every tenant (which would contradict the
  physical-isolation claim in SECURITY.md §1). Checked the live Render dashboard
  directly (Claude in Chrome, user's own logged-in session): the account has
  exactly one resource total — the `kotodama` web service — no Databases section,
  no Postgres instance anywhere. Confirmed the 1GB persistent disk matches
  `render.yaml`'s spec exactly, with daily automatic snapshots retained 7 days
  (bonus finding — closes the "is vessel data actually persistent" question too).
  Production genuinely uses the same per-vessel SQLite-file isolation as
  everywhere else, on that persistent disk. No code or config changes needed —
  this was a verification step, not a bug.
  Confirm each vessel's .db file lives on persistent (not ephemeral) storage on
  Render — data-loss risk as much as a security one.

- [ ] 13.5 Walk `SECURITY.md`'s pre-launch checklist against backstagezilla before
  it goes live for the troupe. Don't skip even if 13.1-13.4 aren't all done —
  re-confirm which gaps are acceptable to ship with vs. which are blocking, with
  the user, at that point.
  - Commit: `phase(13.5): backstagezilla pre-launch security checklist complete`

## Phase 14 — Vessel Modularity: Archetypes & the Improvazilla Vessel

**Goal**: Finish what Phase 5's module system started — make the module list itself
depend on vessel archetype, migrate one more real feature (`shows`) as the dry run,
and get Improvazilla provisioned on it. **Added 2026-10-30. Time-sensitive: Improvazilla
needs to be finished by the week of 2026-11-02** (per `theatre-cms-template.md`) — that's
imminent, treat 14.1 as the priority item over 14.2/14.3 if anything has to be sequenced.
**Model**: Mid-tier for the archetype branch + provisioning picker; cheapest for the
`templates_forge` seed once 14.2 is further along.

- [x] 14.1 **DONE 2026-10-31.** Scope + build the **`performing_arts_school`** archetype — a third, distinct
  archetype value, not a reuse of `school` or the empty `producer` seed (Alex's explicit
  correction to the original two-option framing). Core distinction: unlike plain `school`,
  where `shows` is never offered at all, `performing_arts_school` makes `shows` an
  *available*, togglable module (Improvazilla will likely ship with it off, but the
  archetype class supports it). This means the provisioning picker's module list must
  branch on archetype, not stay a single flat list — folds into 14.3's provisioning hook.
  Full scoping notes in `module-architecture.md` (project memory) under "performing arts
  school archetype scoped" — not yet built, needs its own pass (where in the codebase
  `archetype` is branched on today, e.g. `schedule.py`'s dojo check, needs a third branch).

  **What actually shipped**: `performing_arts_school` added to `ARCHETYPES` in
  `scripts/provision_new_instance.py`; `templates_forge/performing_arts_school/config.json`
  seed stub written (archetype/display_name/description/identity_types/default_config/
  nav_items/color_primary — mirrors `school`'s shape, no `templates/` dir yet, same
  placeholder state as `base`/`producer`/`retailer` today); added to the `"archetypes"`
  list for all 6 existing registry entries in `vessel_engine/modules/_registry.py`
  (challenges, trophies, shifts, class_tracker, wealth_tapestry, client_crud) — Alex's
  call, same toggleable module set as `school`/BigYes; added as a selectable option in
  both admin archetype dropdowns (`base_admin.html`, `tenant_detail.html`), labeled
  "Aether / Craft" to keep the elemental-affinity convention distinct from the other 4.
  **Deliberately NOT done**: no third branch added to `schedule.py`/`roster.py`/
  `finance.py`'s archetype checks — Alex's call was that `performing_arts_school` needs
  its *own* templates, not a reuse of `school`'s `classes.html`/`students.html`, so that
  branch work has no target to point at yet and belongs with the real template build in
  14.4. Until then, provisioning with this archetype falls back to `templates_forge/base`
  (also template-less) and will hit `renderer.py`'s "No template directory found" error on
  first page render — same as `producer`/`retailer` would today. Not a regression; just
  don't provision a real vessel on `performing_arts_school` before 14.4 lands.
  - Commit: `phase(14.1): add performing_arts_school archetype`

- [x] 14.2 **DONE 2026-10-31.** Migrate `shows` into `vessel_engine/modules/shows/` as
  the dry run for migrating a real, non-trivial feature out of monolithic
  `routes/bigyes.py` (same pattern as challenges/trophies/shifts/class_tracker before
  it). Move its 3 tables out of `db_init.py`'s unconditional block into the module's own
  `run_migrations(tenant)`. `default_enabled: True` for BigYes (keeps it invisible
  there), toggle available for `performing_arts_school` vessels once 14.1 lands.

  **What actually shipped** (scope confirmed with Alex via 3 clarifying questions first):
  ticket tiers (`db/bigyes/ticket_tiers.py` + `routes/bigyes_ticket_tiers.py`, 292 lines)
  migrated in alongside the 3 core tables — fully shows-coupled, Alex's call to keep them
  together under one feature gate rather than leave them behind. `/api/show-types`
  (previously stranded in `routes/roster.py` since the original Phase 2 split) moved in
  too — same category of oversight.

  New `vessel_engine/modules/shows/` (db.py, routes.py, __init__.py, MODULE.md, tests/):
  14 routes total (9 show + 4 ticket-tier + show-types), all `@require_feature('shows')`.
  DB layer kept the original `_table_exists`-guard read pattern (get_shows/get_show/
  get_show_types return empty rather than create) and added lazy
  `_ensure_shows_schema()`/`_ensure_ticket_tier_schema()` calls on every write path —
  same self-healing convention already proven by `challenges`/ticket_tiers' own prior
  code, not a new pattern. New `"shows"` entry added to `_registry.py`'s `MODULES` dict
  — the one module whose `"archetypes"` list deliberately does NOT include `"school"`
  (only `"performing_arts_school"`): this is the actual distinction 14.1's archetype
  exists for. BigYes keeps shows via `default_enabled: True` regardless, since nothing
  reads `"archetypes"` at runtime yet (that's 14.3's job).

  **Cross-cutting call sites gated**, per Alex's answer on context.py extended
  consistently to the other 2 shared dashboard builders that call the same functions:
  `context.py`'s `_build_bigyes_context()`, `finance.py`'s 2 report builders, and
  `settings.py`'s dashboard + volunteer-section builder all now check
  `feature_enabled(tenant, 'shows')` before calling `get_shows()`/`get_show_types()`,
  rather than relying on the already-safe-but-implicit empty-list fallback.

  **Nav gating**: `partials/_sidebar.html`'s `/backstage/shows` link wrapped in
  `feature_enabled(g.tenant, 'shows')`, same convention as the `shifts` fix. Other
  internal links to `/backstage/shows` (admin.html, comms.html, backstage_layout.html,
  backstage_volunteer_shifts.html, `_shows_bookings_js.html`) deliberately NOT touched —
  scope was the primary nav only, matching what was actually asked; a disabled vessel's
  route still 404s regardless of any internal link pointing at it.

  **`volunteer_shifts`' FK to `{prefix}_shows(id)`** stays unconditional in `db_init.py`
  — SQLite doesn't validate FK targets at `CREATE TABLE` time, and nothing inserts into
  `volunteer_shifts` without `create_show()` running first, so a shows-disabled vessel's
  shifts table just stays empty. Not a new risk; confirmed by reading `db_init.py`
  directly before deciding not to touch it.

  Old files deleted (moved to `_to_delete/` — device bridge can't unlink mounted files
  directly, same as every other delete this project does; actual `rm` is Alex's, from
  his own terminal): `vessel_engine/db/bigyes/shows.py`,
  `vessel_engine/db/bigyes/ticket_tiers.py`, `vessel_engine/routes/bigyes_ticket_tiers.py`.
  `tests/test_ticket_tiers.py` (21 real pre-existing tests, Phase 6.12b) — import path
  updated to the new module location, nothing else about it changed.

  **Test suite run** (per "we want to run tests always" — KOTODAMA_CRITICAL_RULES.md):
  used the documented tar-snapshot workaround (device_bash has no network) to build a
  venv and run pytest in the cloud container. Found and fixed one real regression from
  this migration: `tests/test_ticket_tiers.py`'s HTTP-layer tests (`TestTicketTierApi`)
  broke because the newly-gated routes 404 for a freshly provisioned vessel with no
  `"shows"` Rune flag set — fixed the `api_show_id` fixture to explicitly enable it
  before hitting the routes. 209 passed, 1 pre-existing unrelated failure
  (`test_nd_mode_views.py::test_inline_scripts_are_syntactically_valid[ensemble_room.html]`
  — a test-harness mock-context gap predating this migration; `ensemble_room.html` and
  its route were not touched by 14.2).

  **Blocking finding, now resolved**: `default_enabled: True` in `_registry.py` is
  documentation only — nothing reads it at runtime. `feature_enabled()` only reads the
  vessel's stored Rune `features` dict, and `shows` was not in
  `tenant_service.DEFAULT_CONFIG`. Flagged to Alex as release-blocking; **Alex ran
  `python scripts/enable_module.py bigyes shows` from his terminal and confirmed it's
  enabled** — BigYes's shows pages are safe to deploy. (The same gap — registry
  `default_enabled` not being auto-applied at provisioning — still exists for every
  other optional module and for any future vessel; closing it properly is Phase 14.3's
  job, not patched here beyond this one vessel.)
  - Commit: `phase(14.2): migrate shows into vessel_engine/modules/shows/`

- [x] 14.3 **DONE 2026-11-01.** Wired the provisioning picker.

  **What actually shipped**: `kotodama_admin/routes.py::conjure_vessel()` now builds a
  `features` dict from submitted `feature_<module_id>` checkboxes, scoped to whichever
  `_registry.py` `MODULES` entries list the submitted archetype in their `"archetypes"`
  — re-checked server-side (not trusted from which boxes the client's JS happened to
  show), so a module not offered for the chosen archetype can never be force-enabled via
  a crafted form post. Core features (`wealth_tapestry`, `client_crud`) are forced `True`
  regardless of form content, same convention as `inscribe_runes()`'s `CORE_FEATURES`
  handling. Built dict passed as `config_overrides={'features': features}`; selected
  non-core module ids collected separately as `modules_to_migrate`.

  `scripts/provision_new_instance.py`: `provision()` gained `config_overrides` and
  `modules_to_migrate` params. `config_overrides` threads straight into
  `create_tenant()` (which already accepted it — unused until now). New
  `_run_module_migrations()` helper runs each selected module's `run_migrations(tenant)`
  right after `create_tenant()` returns, wrapped in `app.app_context()` — same
  convention `scripts/enable_module.py` already uses, since `run_migrations()` calls
  `get_tenant_db()` which caches on Flask's request-scoped `g`. Safe whether `provision()`
  runs standalone (CLI, no ambient context) or inside the live `conjure_vessel()` request
  (ambient context already pushed — Flask app contexts nest).

  Clarifying questions asked first (per project convention), answers: core features shown
  disabled+checked for visual parity with `inscribe_runes.html`, rather than omitted;
  archetypes with zero registry entries (`base`/`dojo`/`gym`/`retailer`/`producer`) show no
  modules section at all, no placeholder note; nothing pre-checked by default for a *new*
  vessel regardless of each module's registry `default_enabled` — that flag only ever
  meant "existing vessel's grandfathered behavior" (BigYes/shows), never a recommendation
  for provisioning, so a new performing_arts_school vessel does NOT get `shows` checked
  automatically; module rows filter live via JS keyed off the archetype `<select>`'s
  `onchange`, matching the existing `syncSubdomain()` convention, rather than showing
  every module always and relying on a silent server-side drop.

  Templates: `base_admin.html` and `tenant_detail.html` (duplicated conjure-modal forms,
  same pattern as every other modal duplicated across these two files) both gained a
  `#conjure-modules-section` block looping `modules.items()` (now passed from
  `scrying_pool()`/`vessels()` as `modules=MODULES`), each row carrying
  `data-archetypes="..."` for the new shared `filterConjureModules()` JS function
  (added once, to `base_admin.html`'s script block — inherited by `tenant_detail.html`
  via `{% extends %}`). The archetype `<select>` in both files gained
  `id="conjure-archetype"` and `onchange="filterConjureModules(this.value)"`.

  **Real bug found and fixed while running tests (drive-by, not part of 14.3's own
  scope, but release-blocking)**: `vessel_engine/context.py` imports
  `vessel_engine.modules.shows.db` at module level (Phase 14.2), and
  `vessel_engine/modules/shows/routes.py` imported `_build_bigyes_context` from
  `vessel_engine.context` at module level too — a genuine circular import. Reproduced
  with a direct `import app` on a cold interpreter: **`app.py` crashes on startup, 100%
  of the time, on current `staging`** (confirmed by running `from vessel_engine.routes
  import vessel_bp` standalone and via `import app` — both fail with `ImportError:
  cannot import name '_build_bigyes_context' from partially initialized module
  'vessel_engine.context'`). 14.2's own "verified live" dev-server check must have run
  against a process whose `sys.modules` cache already had `context` fully loaded from
  an earlier import ordering (e.g. a hot-reloaded process from before 14.2 landed),
  which masks this kind of ordering-dependent circular import without actually fixing
  it. **Fixed** by moving `shows/routes.py`'s `_build_bigyes_context` import from module
  level into `backstage_shows()` (its one call site) — the same local-import convention
  that function's other two imports (`database.fetch_all`, `vessel_engine.db` helpers)
  already use for exactly this reason. Re-verified: `import app` now succeeds cleanly.

  **Test suite run** (tar-snapshot workaround, python3.13 venv — note: prior sessions'
  venv used 3.11; 3.13 worked fine here, `psycopg2-binary` needed `libpq-dev` installed
  first, otherwise clean): 229 passed, 1 pre-existing unrelated failure
  (`test_nd_mode_views.py::test_inline_scripts_are_syntactically_valid[ensemble_room.html]`),
  5 pre-existing unrelated errors in `vessel_engine/modules/challenges/tests/` (confirmed
  by running one in isolation: `fixture 'provisioned_vessel' not found` — a conftest.py
  discovery-path issue when that test file is targeted directly rather than collected as
  part of the full suite; matches the "5 pre-existing fixture-scoping errors" already
  logged in project memory from a 2026-10-29 session, not new). No other errors, no
  regressions from either the picker or the circular-import fix.

  **Not committed yet** — per Rule 0/1, handoff is Alex's own terminal.
  - Commit: `phase(14.3): wire archetype-aware module picker into vessel provisioning`

- [x] 14.4 **DONE (shipped to production, see SESSION_STATE 2026-11-10/11; checkbox corrected 2026-11-16).** Originally started 2026-11-03, corrected 2026-11-04. Build
  `templates_forge/performing_arts_school` as a full, restyled copy of BigYes's
  current template set — scope: Alex's standing decision in
  `improvazilla-vessel.md` (project memory) is a **1:1 restyle of BigYes's full
  feature set**, confirmed again in the "Improvazilla Design Standards" Claude
  Doc — not a stripped-down scaffold. Function stays identical page-for-page;
  only the visual skin and the nav/role model change (see below).

  **2026-11-03 shell pass** (first build, offline-verified, not yet shown to
  Alex): `static/css/tokens.css` (full `--im-*` Day/Night token set),
  `static/tailwind.config.js`, `static/css/components.css`/`layout.css`/
  `overrides.css` (mechanical `--by-*→--im-*` substitution from BigYes),
  `templates/base.html`, `templates/partials/_sidebar.html` (hand-written,
  Stage/Teaching/Backstage groups per the doc's merged-home design),
  `_byselect.html`/`_inbox_btn.html`/`_inbox_modal.html`/`_forced_pw_modal.html`
  (mechanical port). Real bug caught: a literal `*/` inside a tokens.css
  comment ("surface-*/ink-*") silently closed the file's opening comment block
  early, breaking every custom property after it — fixed by adding a space.

  **2026-11-04 — corrected against real feedback, then against the real
  mockups.** Alex reviewed the first screenshot and called out three things,
  in order: (1) "that screenshot is terrible, the CSS looks completely
  broken" — BigYes defines `.nav-item`/`.ico`/`.hairline` per-page inline
  (confirmed via grep: every full template carries its own byte-identical
  copy), not centrally, so the ported base.html/_sidebar.html had zero
  styling for them. Fixed by centralizing into Improvazilla's own
  `components.css`. (2) "you seem to have rehashed even the bigyes logo" —
  the wordmark had kept BigYes's skewed-color-block chip mechanic
  (`<span class="im-gold-block">`) with just a text swap, which isn't a
  distinct identity. Removed that rule entirely. (3) "why are you
  provisioning it outside? It's not even in the sanctum vessel registry" —
  this was a misunderstanding of how the offline verification was described,
  not an actual provisioning: clarified that nothing was ever provisioned
  (no `instances/improvazilla/`, nothing in `kotodama.db`, Sanctum/Scrying
  Pool untouched) and that the only "outside" activity is an ephemeral
  `/tmp` scratch copy in the cloud session used solely for the Tailwind
  build + Playwright screenshot.

  Rather than keep guessing from the text-only Design Standards doc, pulled
  the real Design canvas mockups (19 screens, built *after* the doc — the
  doc itself says to treat the canvas as authoritative for anything that
  drifted). Read `StageManagerHome.dc.html` and `Main.dc.html` in full. That
  surfaced two more corrections once shown to Alex: (4) the wordmark was
  duplicated — shown in both the top-bar header and the sidebar; the mockup
  only has it in the sidebar, so removed it from `base.html`'s header
  (its first replacement attempt, applying a red registration-shift shadow
  to the nav wordmark, was also wrong — the mockup shows the small nav/
  sidebar wordmark completely plain; the shadow device belongs on the large
  96px hero wordmark on the login screen, in gold not red — reserved as
  `.im-wordmark-hero`, not yet used anywhere). (5) "I'm missing all the pop
  art references and black and white images" — partly because the
  screenshot's body content was placeholder text written only to
  sanity-check the CSS chain, never replaced with real page content; built
  the actual `StageManagerHome` dashboard body (stat grid, week strip,
  Activity Box / Live Challenge panels) in new `templates/admin.html`, with
  new `.im-statcard`/`.im-weekstrip`/`.im-daycell`/`.im-classchip`/
  `.im-panel` classes in `components.css`. Also rebuilt `_sidebar.html`'s
  nav-item styling to match the mockup exactly — no icons at all (mockup's
  `.side-link` is plain text; first pass had carried over BigYes's
  per-link SVG icon + gold-left-border-active pattern), active state is now
  a solid `ink-900` pill with `gold-300` text, matching
  `.side-link.active{background:#1B1511;color:#F2C869}` in the mockup.
  Separately, Alex confirmed he wants the halftone/sunburst pop-art texture
  applied **more broadly** than the doc's own stated scope (Hero component +
  real photography only) — added a subtle sitewide halftone dot-grid wash to
  `layout.css`'s `body` rule (day + night variants), reusing the doc's own
  "dot-grid overlay at multiply blend" implementation note at low opacity so
  admin screens stay legible.

  **Verified**: offline only (Jinja render with a stub context +
  `jinja2.Environment`, real compiled Tailwind build, Playwright screenshot)
  — no live vessel exists yet to test against (`14.5` is unstarted). Every
  fix in this pass was re-rendered and re-screenshotted before being shown
  to Alex, each screenshot sent via SendUserFile.

  **Committed** in `bea0f2c` on `staging` (2026-11-04 pass), `d207a36` (docs
  follow-up), `7205db6` and `f4bc23a` (2026-11-06 pass, below).

  **2026-11-06 — second real screen built (login), then a two-round saga
  over the login screen's "feature photo" slot.** Session resumed cold
  (cache cleared) via the normal CLAUDE.md → SESSION_STATE.md order;
  confirmed the 2026-11-04 commits had already landed on `origin/staging`
  before continuing.

  Built `templates/login.html` from the real mockup (`Main.dc.html`) — the
  one screen with the doc's actual Hero (sunburst `repeating-conic-gradient`
  + halftone dot overlay) and what was then still thought to be a
  "PosterPhoto" component. New `.im-stage` class in `components.css` for the
  Hero background. First real use of `.im-wordmark-hero` (reserved since
  2026-11-04). Form kept 1:1 with BigYes's `login.html` — same
  `POST /login`, field names, no CSRF field (BigYes's doesn't have one
  either). One real bug caught: Chromium's native blue `:focus` ring on the
  autofocused email field doubled up with the existing gold
  `:focus-visible` rule — fixed with a scoped `outline: none` on plain
  `:focus` for inputs/textareas/selects in `overrides.css`.

  The screen's feature-image slot then went through two rejected attempts
  in one evening:
  1. Tried sourcing a real photo — used Claude in Chrome to find a
     free-license stand-up-comedy photo on Pexels, downloaded it, but
     couldn't bring it into the container (the device bridge's folder-access
     request to `~/Downloads` was denied by the auto-mode classifier).
     Before that was resolved, Alex said plainly: "that picture is a random
     man. I don't want pics of random people, I want comic book pop art
     drawings and sketches in black and white." This is actually a better
     reading of the doc's own reference image anyway — "a screaming B-movie
     starlet cut out in high-contrast black-and-white" describes an
     illustrated comic cutout, not a photograph; the doc's "real
     photography... duotone → halftone" line had been misread as calling
     for photo treatment.
  2. Dropped photos entirely; drew an original SVG illustration instead — a
     laughing performer silhouette in bold ink with Ben-Day halftone-dot
     shading, built with a luminance `<mask>` so the dots were true alpha
     transparency (not a color fill), cropped tight to the figure per
     Alex's follow-up ("cropped and with alpha layered invisible
     backgrounds so they blend seamlessly with the UI elements"). Verified
     it blended correctly against the sunburst, a card, and a dark
     background. Alex's verdict: "please remove the black figures, they're
     embarrassing" — referring to both this new illustration *and* the
     original mockup's mascot silhouette (ported back on 2026-11-03/04),
     which had been sitting there unquestioned the whole time.

  **Result**: both figures removed from `login.html`. The screen's left
  column is now just the "TOKYO COMEDY STORE PRESENTS" tag, the wordmark,
  and the subtitle — no feature-image element. Deleted the
  now-unreferenced `static/img/posterphoto-performer.svg` and its empty
  parent dir, and replaced `components.css`'s short-lived `.im-posterphoto`
  rule with a plain note (below) rather than another guess.

  **Committed** in `7205db6` (login build) and `f4bc23a` (figure removal),
  both on `staging`, both pushed.

  **Known gaps, carried forward**:
  1. `nd-mode.css` (525 lines in BigYes) still **not ported** — ND mode is
     "carried over as-is, restyled to the Improvazilla voice" per the doc;
     `base.html`'s link to it currently 404s harmlessly.
  2. **Open decision, not blocking**: display typeface Anton (doc's primary
     pick) vs. Marcellus — implemented as Anton for now, single CSS variable
     to swap later if Alex prefers Marcellus.
  3. The sidebar's gold ✦ badge on the Finances link isn't in the actual
     `StageManagerHome.dc.html` markup (plain text link there) — kept from
     an earlier pass since it matches the doc's narrative description;
     worth confirming against the real screen rather than assuming it's
     right just because it wasn't flagged yet.
  4. **PosterPhoto / "feature image" slot is unresolved, not just deferred.**
     Two different approaches (a real stock photo, then an original
     ink+halftone illustration) were both tried and explicitly rejected on
     the login screen in the same session. The slot is currently empty —
     correct as of now, but **do not reintroduce an illustrated figure, a
     stock photo, or any other feature-image element on login or any other
     screen without checking with Alex first.** A third unprompted guess
     isn't warranted.
  5. ~~Remaining ~16 screens~~ **SUPERSEDED, see 2026-11-06 background-push
     entry below** — most of these are now built.
  - Files touched 2026-11-04 pass: `static/css/components.css`,
    `static/css/layout.css`, `templates/base.html`,
    `templates/partials/_sidebar.html`, `templates/admin.html` (new).
  - Files touched 2026-11-06 pass: `templates/login.html` (new),
    `static/css/components.css`, `static/css/overrides.css`.

  **2026-11-06 — background MVP push (Alex: "keep going for as much as you
  can without my intervention... MVP by tomorrow at the latest").** Worked
  without further check-ins per that instruction; communicated back via
  chat (not here) that full production fidelity on all 19 screens plus an
  actual staging→main deploy in this window isn't realistic to the
  project's normal bar, while committing to maximum real progress with
  every gap honestly flagged rather than papered over.

  Built, all reading their real route's source context first (grep/read,
  never guessed): `profile.html` (StudentProfile — `settings.py::profile()`,
  resolved the two candidate `get_student_trophies` implementations to the
  live one in `db/bigyes/trophies.py:362`), `ensemble_room.html` (TeacherHome
  — `bigyes.py::ensemble_room()`, Activity Box ports BigYes's real 50-game
  static library verbatim since it was always hardcoded JS there, Deploy
  Challenge wired to the real `POST /api/challenge/deploy` contract),
  `classes.html` (ClassesCohorts — `schedule.py::classes()`, week view only,
  month view + edit/enroll modals scoped out), `volunteer_shifts.html` +
  `backstage_volunteer_shifts.html` (both real routes in
  `modules/shifts/routes.py`; both genuinely render their empty states on a
  shows-less Improvazilla).

  **Also fixed a real bug in the existing `admin.html`**: it had been built
  against invented context names (`stat_active_classes`, `week_strip`,
  `activity_box`, `live_challenge`) that `_build_bigyes_context()` never
  actually returns — would have silently shown all zeros/placeholders in
  production. Rewrote against the verified real keys, and added the missing
  `show_roster` branch so this one file correctly serves both
  `dashboard()` (StageManagerHome) and `performers()` (Performers table,
  using real `identity`/`is_volunteer`/`is_active`/`enrolled_classes`).
  Confirmed `AccountConfig.dc.html` isn't a separate route at all — it's the
  header avatar dropdown (already live in `base.html`) opening onto
  `settings.html`'s existing fields; no new file needed.

  **Gaps found and written down, not hidden**:
  - ~~`ShowsBookings.dc.html` has no backend route~~ **CORRECTED, same
    background push, later pass**: the route exists at `/backstage/shows`
    (`modules/shows/routes.py::backstage_shows()`, behind
    `@require_feature('shows')`) — missed it on the first grep pass (only
    searched literal `/shows`/`/bookings` paths). Built it: a third
    `show_section == 'shows_bookings'` branch in `admin.html`, real `shows`
    fields (`title/day/time/date/capacity/tickets_sold`), on-sale/sold-out
    badges derived from those (no stored status column exists), "+ ADD
    SHOW" wired to the real `/api/show/create` contract, "EDIT" left
    disabled (no per-show edit screen built). All 19 real screens now have
    a route + template; only ND-mode variants remain deferred.
  - `classes.html`'s week/month calendar views are both done (month view
    added later in this same push, with a working "+ ADD CLASS" form too);
    only the per-class edit/enroll modals remain out of scope.
  - The three ND-mode variants remain out of scope (gap #1 above, unchanged).
  - **Improvazilla is still not provisioned.** `provision_new_instance.py`
    does `git init` + commit + submodule registration + a tenant-DB write —
    exactly the class of action AI_LAWS.md/the kotodama skill reserve for
    Alex's own terminal, so it was not run. Proposed command for Alex:
    `python scripts/provision_new_instance.py --slug improvazilla --name
    "Tokyo Comedy Store" --subdomain improvazilla.localhost --archetype
    performing_arts_school`. Until that runs, **nothing above has been
    checked live** in Chrome/localhost:5004 — verification this pass was
    reading the real route source and matching context var-for-var, not
    rendering.
  - Nothing committed or pushed this pass (Rule 0/1 — Alex's terminal,
    `bash scripts/git-clean.sh` first).
  - Files touched: `templates/{profile,ensemble_room,classes,
    volunteer_shifts,backstage_volunteer_shifts,admin}.html` (new/rewritten).

- [x] 14.5 **DONE 2026-11 (live in production, owner Chris Wells; checkbox corrected 2026-11-16).** Provision Improvazilla itself (`instances/improvazilla/`) from the 14.4 seed,
  confirm it starts clean, `shows` off by default, and hand off to Alex for his
  MeetUp-integration work (tracked separately, not part of this phase).
  - Commit: `phase(14.5): provision Improvazilla vessel`

Open items carried over from the module-architecture design that still apply here, not
yet resolved (see `module-architecture.md` for full context): nav-vs-route gating as a
standing convention every future module must follow; confirming `run_migrations` stays
additive/idempotent so toggling a module off/on never loses data; `wealth_tapestry`'s
vestigial, unenforced flag; the "messaging" naming collision between the unmigrated real
Callboard and an empty `modules/messaging` stub.

---

## Phase 15 — BigYes Production-Readiness Audit (backfilled 2026-11-03)

**Goal**: Alex's directive (2026-11-02, overriding Phase 14 for its duration): "make sure
bigyes is perfectly functional before we provision anything." Full functional/visual
audit across Admin + Teacher roles, desktop + mobile, messaging + mailing. This phase
was executed and shipped to `staging` in the 2026-11-02/03 session but never written up
here at the time — this entry backfills it from the commit history and session notes so
the plan file matches what's actually live. All items below are DONE and already in
`staging` (parent `0e04c1c`, bigyes submodule `7723f0e`); nothing here is still pending.

- [x] 15.1 **Messaging audience-leak bug.** `ensemble_room.html`'s `_msgSelected` Map
  (staged recipients for the teacher Message modal) was never cleared on modal close,
  and `openMsgModal()` silently fell back to preselecting `STATE.selectedId` (whatever
  class was highlighted in the sidebar) when no explicit target was passed — could send
  a message to the wrong audience. Backend (`comms.py`) was already correct; pure
  frontend state bug. Fixed both; verified live end-to-end (empty-modal check, single-
  class send, Callboard Inbox Activity cross-check — exactly 1 recipient reached).

- [x] 15.2 **Three hardcoded-zero display bugs** (same defect class as the earlier
  Finances `total_gross` bug): Dashboard "This Week" enrollment counts
  (`vessel_engine/context.py`'s `week_sessions` builder), Reports volunteer
  `shifts_claimed` (`vessel_engine/routes/finance.py`), and enrollment-cap "/0" display
  in `ensemble_room.html` (now matches `classes.html`'s existing "No cap" convention).
  Two similar-looking cases inspected and correctly left alone:
  `api_reports_show_efficiency`'s zero revenue is a seeded-data issue, not a code bug;
  `api_reports_seasonal_trends` is a genuine unbuilt stub (real feature work, out of
  scope here).

- [x] 15.3 **Mobile-responsive pass — code-reviewed, not pixel-verified.** Browser-resize
  tooling was non-functional this session (`resize_window` had no effect; the built-in
  browser pane can't reach `bigyes.lvh.me:5004`, same network-isolation limit as
  `device_bash`). Reviewed instead: hamburger+drawer nav pattern on both admin/teacher
  layouts, `.by-table-wrap` horizontal-scroll wrapper on every wide table — both present
  and gated by real `@media` rules on every page checked. Flagged as not fully verified;
  a real pixel-level mobile check is still owed whenever resize tooling works again.

- [x] 15.4 **Scene Library — spec written, not built.** Full design in
  `scene-library-feature.md` (project memory). Frontend (`scene_library.html`) is
  already fully built and calls a complete CRUD contract
  (`/api/spontaneity/pool/*`); only the backend is a stub (two dead stub routes, no DB
  table). Alex resolved the open questions: Who/What/Where categories
  (characters/relationships/locations), seeded starter content, ownership-based edit
  permissions (teachers edit their own entries, stage_manager edits anything), and
  Challenge-library linking included in scope. **Ready to build, not started** — carried
  forward as its own backlog item, not part of this phase's completion.

- [x] 15.5 **Inbox Bulk Delete — built from scratch** (an earlier assumption that a
  Bulk Delete feature already existed and was just buggy was wrong — verified via
  DOM/DB inspection, zero delete route existed anywhere). Added
  `delete_inbox_messages()` + `POST /api/comms/inbox/bulk-delete`
  (stage_manager/owner/finance-access gated) + checkbox/select-count/Bulk-Delete UI on
  Callboard's Inbox Activity tab, reusing the existing `byConfirm()` dialog. Verified
  live — all 56 stale test rows deleted from the live Inbox, confirmed clean on reload.

- [x] 15.6 **Tailwind CDN → compiled build-step migration.** Found 12 independently-
  drifted inline `tailwind.config` blocks (one per template, two already carrying patch-
  comment history of the same class-dropping bug) instead of one canonical config.
  Generated one `tailwind.config.js` from `tokens.css`'s 54 `--by-*` tokens, built via
  the cloud-container npm workaround (`device_bash` has no network), coverage-verified
  against every real `by-*` class used app-wide, then swapped the CDN `<script>` +
  inline config for the compiled `tailwind-build.css` link across all 12 templates.
  **Mid-swap mistake caught and recovered**: a first-pass regex over-matched and deleted
  200–700+ lines from 9 files before anything loaded in a browser; caught via
  `git diff --stat`, Alex approved a `git checkout --` restore of just those 9 files,
  redone safely with exact-text matching per file. All 12 templates live-verified
  afterward (Dashboard, Classes, Ensemble Room, Finances, Reports, Class Reports,
  Callboard) — no console errors, correct computed colors
  (`getComputedStyle` on a `by-yes` element → exact `#FFC629` match), zero remaining
  `cdn.tailwindcss.com` references in `document.scripts`. Login page not live-verified
  (would have required logging Alex's session out) — low-risk, confirmed structurally
  (no `by-`-prefixed utility classes used there).
  **Two small loose ends, flagged, not fixed**: `bg-by-tomato-soft` references an
  undefined token (pre-existing, never worked, predates this migration);
  `class_reports.html`'s `by-success-green` shifted slightly to match the now-canonical
  token value (old inline config hardcoded a different hex).

- [x] 15.7 **Commit handoff closed out (2026-11-03).** bigyes submodule `7723f0e` and
  parent repo (`e33c675` + `0e04c1c` submodule-pointer bump) both pushed clean to
  `origin/staging` (confirmed 0 ahead/0 behind). Parent's recorded bigyes pointer now
  correctly matches bigyes's actual HEAD. **Still on `staging` only, not merged to
  `main`** — production `/health` still reports the pre-audit SHA `d932482`; no action
  needed until Alex decides to cut a `staging`→`main` release.

**Not part of this phase, resumed after it**: Phase 14.4/14.5 (performing_arts_school
seed, Improvazilla provisioning) — paused for this phase's duration per Alex's priority
call, resumed immediately after.

---

## Phase 16 — Showcases: Units, Eligibility, Sign-up & Gamification (Improvazilla)

**Added 2026-11-19 (Alex).** A class (e.g. Saturday long-form) can run many sessions per year
and feed several showcases. Sessions are grouped into **showcase units** by date range; a
student must attend enough sessions of a unit to be eligible for that unit's **showcase** (the
show on a date). **Model**: mid-tier for schema/routes, cheapest for tests/docs/UI wiring.
Lives in its own module `vessel_engine/modules/showcases/` (module contract, feature flag
`showcases`, archetype `performing_arts_school`). No code in `routes/schedule.py` (985 lines).

**Decisions (Alex, 2026-11-19):**
- Per-unit requirement: threshold type `percent` (default 70) or `sessions` (fixed number).
- Attended = present + late. Total = all non-cancelled sessions in the unit's date range
  (class_sessions rows + weekly pattern for past dates), future ones included.
- Status: `eligible` / `can_qualify` / `cannot_qualify`; Stage Manager/owner can override per student.
- One showcase per unit: date optional ("Date TBA"), venue, notes, sign-ups open/closed.
- Eligible students only may sign up (even while date is TBA); may withdraw until SM closes sign-ups.
- Gamification, fixed constants in one config: streak = 3 consecutive attended sessions = +5 pts;
  becoming eligible = +20 pts; each award once per student+unit (UNIQUE key). Manual override
  notifies but gives no points. Awards are never clawed back.
- Eligible notice = inbox message + student dashboard banner (no email).
- Student sees own progress (X attended, Y more to go) on dashboard; new student views need an
  ND-mode version and Japanese strings (Law 11).
- Units of one class may not overlap; end >= start; switch off hides units but keeps data.

**Order (backend first, UI batched for browser checks in Alex's Chrome on localhost:5004):**

- [x] 16.1 **DONE 2026-11-19.** Module skeleton + units schema + CRUD + validation + tests (`modules/showcases/{validation,db}.py`; registry entry `showcases`; 58 tests).
- [x] 16.2 **DONE 2026-11-19.** Eligibility calculation: pure rules (`eligibility.py`) + sessions/roll-call reader (`progress.py`), 31 tests.
- [x] 16.3 **DONE 2026-11-19.** Showcase / sign-up / award tables + tests.
- [x] 16.4 **DONE 2026-11-19.** Streak + award logic, idempotent; single hook in roll-call route; tests.
- [x] 16.5 **DONE 2026-11-19.** Eligible notification (inbox message + banner flag); tests.
- [x] 16.6a **DONE 2026-11-19.** Unit routes + permission tests (`modules/showcases/routes.py`; SM/owner change, teacher reads, student 403; feature-gated; `describe_unit` gives the live 'Needs X of Y' numbers). Reordered ahead of 16.3 so Alex can see the Edit Class UI early.
- [x] 16.6b **DONE 2026-11-19.** Routes for showcase date/venue, sign-up, withdraw, close, override (after 16.3).
- [x] 16.7a **BUILT 2026-11-19; Claude checked it in Alex's Chrome (light mode: switch, add, save, remove, themed confirm, no console errors); dark + ND mode still to check; was awaiting Alex's Chrome check (module must first be enabled locally: `python scripts/enable_module.py improvazilla showcases` inside the venv, then restart; see SESSION_STATE handoff).** Edit Class slide-over: showcase switch + units editor (`partials/_showcase_units_editor.html`, `static/css/showcases.css`, 2 hooks in `classes.html`), Japanese strings added. **Chrome-checked 2026-11-20 (standard + ND, no console errors); dark mode not checked.**
- [x] 16.7b **BUILT 2026-11-19.** Showcase date/venue/notes, sign-up list + count in the same editor. **Chrome check.** **Chrome-checked 2026-11-20 (standard + ND, no console errors); dark mode not checked.**
- [x] 16.8 **BUILT 2026-11-19.** Class summary modal + attendance page: counts, status, override. **Chrome check.** **Chrome-checked 2026-11-20 (standard + ND, no console errors); dark mode not checked.**
- [x] 16.9 **BUILT 2026-11-19.** Also built: Showcases page, ND tooltip, ND/mobile overflow fixes. Student dashboard: progress card, streak, banner, sign-up page, ND version, ja strings. **Chrome check.** **Chrome-checked 2026-11-20 (standard + ND, no console errors); dark mode not checked.**
- [x] 16.10 **DONE 2026-11-19.** Docs: MODULE.md, CHANGELOG.md, IMPROVAZILLA_DESIGN.md, SESSION_STATE.md.

Rollout note: after merge, enable on Improvazilla with `python scripts/enable_module.py improvazilla showcases`
(local and production).

---

## Phase 17 — Promotions: Random Prize Draw for Yes-And Points (Improvazilla)

Students earn Yes-And points; staff define promotions; students spend points on a random draw. Module `vessel_engine/modules/promotions/`. All user-facing copy in improv voice (funny), EN + JA. See SESSION_STATE.md (2026-11-20, Phase 17) for the confirmed decisions.

- [x] **17.1** Schema, validation, DB layer (`config.py`, `validation.py`, `db.py`, `__init__.py`; tests)
- [x] **17.2** Random draw service (`redeem.py`: `prize_pool`, atomic `redeem_random`; tests)
- [x] **17.3** On win: improv-voice email (`email_service`) + inbox message (`send_inbox_message`); transport mocked in tests; email rendered from the vessel's own Tailwind template in `instances/<slug>/email/` and inlined with premailer at send time (per-vessel look, never engine defaults; prize is the hero)
- [x] **17.4** (done 2026-11-20; RULE added same day: one draw per student per rolling 7 days, enforced atomically in `_try_claim`, HTTP 429 `weekly_limit`; students whose email is on `TEST_EMAIL_DOMAINS` (example.com) are exempt for testing; tickets: random code + mark-used; no student sidebar link, Profile link card instead) Routes (maintainer CRUD via `require_sm_access`; student `/redeem-points` page + draw endpoint), registry entry `promotions`, Backstage sidebar link (maintainer) + student sidebar link "Redeem points", route tests
- [x] **17.5** (done 2026-11-23; Chrome-checked incl. phone width) Maintainer page `/promotions` (Backstage): add/edit/delete/activate, icon picker, badge, cost, limit, stock, redemptions list; ND flow
- [x] **17.6** (DONE 2026-11-24, Chrome-checked: standard, phone width, ND + JA, win modal; fixed untranslated 'Not yet'. Was: page + win modal + PNG save + print written 2026-11-20; JS syntax-checked, NOT yet Chrome-verified; ND home entry and Profile points still open) Student "Redeem points" page: gold/treasure cards, eligible vs locked, draw animation + reveal, reduced-motion fallback, ND mode; single link card on dashboard/ND home (no redeem UI there); Profile shows available balance + lifetime earned
- [x] **17.7** (done 2026-11-23: i18n for 17.4/17.6 strings DONE: JS dict, pot, ja .po/.mo, JV17; email/inbox JA + MODULE.md DONE 2026-11-23; full suite, production enable, commit handoff still open) i18n (JS dictionary, messages.pot, ja `.po` + `improvazilla_ja.py`), `MODULE.md`, full suite, enable module, commit handoff

---


## Phase 18 — Trophies, Points Scheme, Self Check-in, Default-Password Guard (Improvazilla) — DECIDED, NOT BUILT

Confirmed decisions are in SESSION_STATE.md (2026-11-20, "Trophies & points scheme", "Exclusive trophies", "Self check-in", "Default password"). Build order:

- [x] 18.1 **DONE 2026-11-23 (backend, tests, modal copy, JA; Chrome check by Alex pending; see SESSION_STATE 2026-11-23).** Force-change guard for default password `yesand123` (case-insensitive; flag `must_change_password` at every login; new password must differ in any casing + min length + letter/digit mix; exempt `@example.com`). Reuse `routes/auth.py`, `renderer.py`, `partials/_forced_pw_modal.html`, `routes/settings.py` change endpoint. Check SECURITY.md.
- [x] 18.2 **DONE 2026-11-23 (backend, module `trophy_scheme`, not enabled yet; see SESSION_STATE 2026-11-23).** Trophy catalog with points + new open triggers (first class; classes attended 10/25/50/100; streaks 6/9/12/14 = 6/12/18/36; Iron Attendance 3 months = 40; Opening Night; Showcase Trio = 10 replacing the +5 award; showcases attended 5/10/20). Existing trophies get points; milestones use lifetime points. Awarded once, from now on (no backfill). Trophy points count as lifetime.
- [x] 18.3 **DONE 2026-11-23.** Award points once inside `_check_and_award_trophies`; streak (consecutive scheduled sessions, absence resets, excused/breaks pause) and 3-month no-miss calc.
- [x] 18.1b **DONE 2026-11-23.** Stage-Manager-only password reset on Improvazilla (no public forgot-password; "Send reset link" in Edit Person). See SESSION_STATE 2026-11-23.
- [x] 18.4 **DONE 2026-11-24 (Early Bird, First Responder, Challenge Champion; Front Row wired in 18.8; 8 tests).** Exclusive trophies (one winner per class per moment): Early Bird, Challenge Champion, First Responder, Front Row.
- [x] 18.5 **DONE 2026-11-24 (Profile section + ND step; Chrome-checked ND/JA/phone).** Student dashboard Trophies section: earned + "up for grabs" (3 random from closest-to-earning; exclusives only while available; trigger + progress; holder name once taken).
- [x] 18.6 **DONE 2026-11-24 (standard + JA checked; phone cards pending Alex's re-check on his phone).** Stage manager `/backstage/trophies` page + sidebar link (read-only: icon, trigger, points); one distinct icon per trophy; JA + ND + phone-width checks (no dark mode exists).
- [x] 18.7 **DONE 2026-11-24 (backend + 17 tests; student card incl. simulated-response check, teacher class code live-checked standard/JA/ND/390px, Attendance label, ND steps).** Self check-in: window 15 min before start to 15 min after end; enrolled only; once per session; teacher on-screen code; flagged self-reported with time+IP; Chris can always override.
- [x] 18.8 **DONE 2026-11-24 with 18.7** (`on_self_checkin` in trophy_scheme/exclusive.py; dashboard lists classes whose check-in is open). Front Row trophy (depends on 18.7).
- [x] 18.9 **DONE 2026-11-24.** Tests (full suite green; only the 2 sandbox-only echo tests fail off-Mac), JA catalog (JV24-JV29, messages.pot restored then extended), docs (MODULE.md for trophy_scheme and self_checkin). Tests, JA catalog regeneration, docs.

- [x] Finances (Improvazilla): class table rebuilt per session with period filter (2026-11-20). Open: ND finance view, show revenue in period cards.

## Phase 19 — Client demo fixes (ImprovazApp, then called Improvazilla), 2026-11-27

- [x] 19.1 Demo owner (KamiSama) enrolled in every active class and teacher of every class; automated showcase flow through all three views (`tests/test_demo_owner.py`).
- [x] 19.2 Browser walk-through of the showcase workflow on staging (standard, ND, JA, 390px), 2026-11-28; found rough edges fixed (live roll call counts, one-step enable, requirement reset, ND teacher showcases button).
- [ ] 19.3 Release staging -> main and repeat the walk-through in production as KamiSama. (2026-12-04: NOT done. Production = 0ca4d51; the merge bccd549 sits unpushed on the 2021 Mac's local `main`. See SESSION_STATE START HERE.)
- [ ] 19.4 Collect and fix the remaining demo bugs (list pending from Alex).
- [x] 19.5 Class enrollment (2026-11-28): Students manager (one or many, bulk remove, over-capacity warning) from the Classes table, Edit Class, class summary and ND card; EN + JA; `tests/test_class_students.py`.
- [x] 19.6 Browser check of 19.5 in Alex's Chrome (standard, ND, JA, 390px), 2026-11-28; phone-width name wrapping fixed.
- [x] 19.7 Attendance permissions: `/api/attendance`, `/api/attendance/day`, `/attendance` staff only; a teacher only their own classes.
- [x] 19.8 "Sessions attended" excludes absences (Profile + ND).
- [x] 19.9 Roll call lists sign-ups, then enrolled and walk-ins (standard + ND); bulk button marks sign-ups only when there are any.
- [x] 19.10 Walk-ins: any registered student checks in with the class code for that session only (no enrolment); it counts toward the showcase.
- [x] 19.11 Student attendance history (date, class, Present/Late/Absent), Profile + ND.
- [x] 19.12 Showcase progress bar: sessions still needed before sign-up.
- [x] 19.13 Attendance "today" follows the school's time zone.
- [x] 19.14 JA strings, full tests, Chrome check (standard, ND, JA, 390px), docs. Done 2026-11-30. Then 19.3 release (Alex: fix first, one release; demo this week).

---

## Phase 20 — ImprovazApp quality, client demos and documentation (Alex, 2026-11-30) — NOT SCOPED YET
**Name (Alex, 2026-12-04):** the app is now **ImprovazApp** (was Improvazilla). Only what people see changed: slug, folders, database file, `--im-` prefix and `IMPROVAZILLA_DESIGN.md` keep the old name. Dated entries above keep the old name.
- [~] 20.0 Rename to ImprovazApp (2026-12-04): page titles, logo, emails, EN + JA catalogs, engine strings, school template shows each vessel's own name; new address improvazapp.kotodamaapp.com (`vessels.custom_domain`), old address redirects in production (`vessel_engine/canonical_host.py`); `scripts/set_vessel_identity.py`; `tests/test_vessel_identity.py`. Local DB done. **Production pending with the 19.3 release:** run `python scripts/set_vessel_identity.py improvazilla --name ImprovazApp --custom-domain improvazapp.kotodamaapp.com --dry-run`, then without `--dry-run`, then open https://improvazapp.kotodamaapp.com and the old address (must redirect). Meetup group/event names are Meetup's own and still say Improvazilla.
Starts after the 19.3 release. Scope each item with Alex and split into atomic microsteps before building.
- [ ] 20.1 Bug sweep and test coverage across ImprovazApp (start from "seen, not fixed" in SESSION_STATE and 19.4).
- [ ] 20.2 Simplify performers and Meetup linking (client was confused): design first, then build.
- [ ] 20.3 Client demos available in production (demo data only, nothing real changed).
- [ ] 20.4 Manuals and documentation: add a student, mark attendance, showcases.
- [ ] 20.5 Videos for the same actions (after 20.2, so they show the final screens).
- [x] 20.6 Attendance code made clear (Alex, 2026-12-16): the code is an improv word (435 words, in the vessel since 2026-12-17: `instances/improvazilla/checkin_words.json`; the engine reads it, a vessel without one gets 4 digits), case/space/hyphen-insensitive, never reused school-wide within 182 days (rolling 6 months, Alex's choice). Staff "ATTENDANCE CODE" card (`GET /api/checkin-codes/today`) at the top of the stage manager dashboard (also ND), Ensemble Room and Attendance page, plus the ND "Show class code" task: each code shows from 1 hour before class, with its state (staff preview / open now / appears at HH:MM) and a full-screen "Show big". Students still have 15 min before start to 15 min after end. Server does NOT refuse the code to staff earlier (Alex: display only). Checked at 390px 2026-12-17. Goes live with the next release + `enable_module.py improvazilla self_checkin` in production.

### Vessel portfolio (not started)
- DojoDesk: being redone from `github.com/alexholmesv/dojodesk`, see Phase 22 (2026-12-16).
- [ ] RayFitness: delete completely. Needs an itemised list and Alex's explicit yes before anything is removed. Remove it from `.gitmodules` and the parent repo BEFORE its GitHub repo goes, or CI and Render submodule fetches are likely to fail.
- [ ] Later: new public demo vessel created through the engine, to show the functionality to recruiters.

---

## Phase 21 — Safe, hands-off sync, test and release (Alex, 2026-11-30)

### Agreed with Alex
- Two workspaces: plan and discuss in the claude.ai Project chat; build and test in Claude Code running locally on the Mac.
- Alex still commits and pushes, with ONE command. Rule 0 unchanged. No Claude/Anthropic lines in commits or PRs.
  (Superseded 2026-12-02: Claude Code commits to `staging` after the test hook passes and runs the push, which Alex accepts or declines. See GIT_WORKFLOW.md Rule 0.)
- Unfinished or failing work goes to a separate `wip/` branch, never `staging` or `main`.
- Order: safety fixes (21.1-21.4) first, then automation. Suggested (not yet confirmed by Alex): finish 21.1-21.4 before the 19.3 release.

### Rules for every step
- No file or directory deletion without a described list and Alex's explicit yes. Never `rm -rf` a vessel or database.
- Scripts never merge, rebase, reset, stash, force-push or delete on their own. When unsure they stop and say why.
- Every script step ships with pytest tests using throwaway repos in a temp directory, never the real repo or GitHub. Tests must pass on macOS and in CI (Linux).
- Work directly in `~/Developer/kotodama` on `staging` (no git worktrees). AI_LAWS size limits apply.

### Safety fixes
- [ ] 21.1 Push guard (`scripts/hooks/pre-push`) never blocks: `grep -c ... || echo "0"` yields "0\n0", the `-eq` test errors and the push passes. Also check the submodule SHAs recorded in the commit being pushed (not the working tree), and accept any commit contained in the vessel's remote, not only branch tips (`ls-remote` lists tips only). Unreachable remote = block with a clear message. Tests: missing, tip, older pushed commit, offline, failing tests on a push to main.
- [ ] 21.2 `scripts/push_production.sh` runs `git add -A`, commits on the current branch and pushes `main` with no confirmation. Make it refuse and point to GIT_WORKFLOW.md section 4. Remove the "execute without asking" section from `KOTODAMA_SKILL.md` and `KOTODAMA_SKILL 2.md` (edit, do not delete files). Test: exits non-zero, runs no git write.
- [ ] 21.3 `scripts/git-clean.sh` force-kills git processes (including fetch) and removes every lock. Never kill git; if a git process is active on this repo, stop and report; remove only stale locks. Tests for both cases.
- [ ] 21.4 Production checks (with Alex, dashboard sign-in is his): Render Auto-Deploy = "After CI Checks Pass" (`autoDeployTrigger: checksPass`); Render `GITHUB_TOKEN` reads private vessel-bigyes; confirm how production databases are backed up before a release and add that step.

### Automation
- [ ] 21.5 `scripts/sync.sh`: fetch, then fast-forward only, parent and vessels on `staging`. Skip with a stated reason on: uncommitted tracked changes, diverged history, other branch, git operation or lock present, offline. Vessels stay on their branch (no detached HEAD); report if the pinned SHA differs. Reinstall packages when `requirements*.txt` changed. Write a git-ignored status file (`.sync/status.json`: time, Mac, SHAs, result, reason).
- [x] 21.6 Claude Code session-start hook (done 2026-12-02, `.claude/settings.json`; runs `scripts/session-start.sh`, which pulls, reports the other Mac's WIP and, since 2026-12-04, missing Python packages). Re-point it at 21.5 if `sync.sh` is built. Also built: Stop hook saves WIP, pre-commit test hook, ask before push.
- [ ] 21.7 macOS background job per Mac (login + every few minutes) so chat sessions also see current code. Installed copy lives outside the repo; its git calls run with repo hooks disabled. Verify SSH access from the background job on both Macs before relying on it.
- [ ] 21.8 `scripts/ship.sh` (run by Alex): `staging` mode = show files, run tests, ask y/N, commit and push vessel then parent, refuse never-stage paths; `wip` mode = same to `wip/<name>` branches without requiring green tests; `resume` mode = pick up a wip branch on the other Mac. Never targets `main`. Deleting a wip branch needs Alex's yes.
- [ ] 21.9 `scripts/release.sh` (run by Alex, explicit confirmation): require green CI for the exact staging commit, merge per GIT_WORKFLOW.md section 4, push, run `scripts/smoke_test.py` with `--expect-sha`.
- [ ] 21.10 Docs: GIT_WORKFLOW.md and Claude.md Step 0 (read the sync status first and report it); keep CI (`.github/workflows/tests.yml`) as the gate.

---

## Phase 22 — DojoDesk MVP inside Kotodama (Alex, 2026-12-16) — IN PROGRESS (setup, dojos, layout, dashboard done; features not started)
Source: `github.com/alexholmesv/dojodesk` (`db72d2a`) + `~/Documents/Coding/Old projects/dojodesk-old`.
Full review and mapping: `DOJODESK_REVIEW.md`. ImprovazApp is paused while this runs (Alex).
Port ideas and wording, not code: the old app is Flask-SQLAlchemy and breaks AI_LAWS size limits.

### Decided with Alex (2026-12-16)
- **One `dojodesk` vessel with several dojos inside** (e.g. Ranai Karate, Ranai Jojutsu), with a dojo
  switcher, like the old app. Engine side stays vessel-agnostic: a generic "branches" concept
  (Runes `multi_branch`), shown as "Dojo" in DojoDesk's own templates.
- **Start clean**: no member data imported. Seed demo data only. The old local DB is reference only.
- **MVP scope**: user management (four roles), belts (kyu/dan + history), news & announcements with
  comments and reactions, events with RSVP, monthly fees & finances, inactivity periods.
  Later: HDKI passport, WhatsApp, public registration (off), billing plans.
- **Look**: port the old dark purple/indigo DojoDesk theme and bottom pill nav into `tokens.css`.
- Role mapping: superadmin → KamiSama (Scrying Pool, no vessel panel); sensei → `owner`/`manager`
  with `can_view_finances` and access to chosen dojos; admin → `manager` without finances;
  student → `student` + `dd_clients`.
- Usual vessel rules: no public password reset unless decided, ND mode on every view, every view
  readable at ~390px, every string via i18n (EN + ES first; CA and JA from the old `.po` files).

### 22.0 Preparation
- [ ] 22.0.1 Alex: rotate the password hard-coded in the old repo's `seed_production.py` wherever it is still used (it is in git history; repo private).
- [x] 22.0.2 `vessel-dojodesk` had only `main` (`29dd748`): `staging` created from it and pushed 2026-12-16; submodule checked out on `staging`.
- [x] 22.0.3 Removed 116 old files from the vessel's `staging` with Alex's yes (2026-12-16, vessel `c05b136`): 38 old templates, 69 old uploads (`static/uploads/`), 9 junk files. Kept `.gitignore`, `DOJODESK_DESIGN.md`, `config.json`, `tokens.css`, `overrides.css`, `tailwind.config.js`. `dojodesk.db` untouched. The vessel has no pages until 22.2.
- [x] 22.0.4 `DOJODESK_DESIGN.md` + `tokens.css` rewritten from the old `shared/base.html` dark look (2026-12-16): single `--dd-*` namespace, belt colours + text/accent as tokens (all ≥ 4.5:1), button gradient deepened for contrast, ND token block. `overrides.css` emptied (old rules targeted removed templates), `tailwind.config.js` mapped to `--dd-*`. Added to 22.1.1: dojo record gets a watermark-kanji field (old app hard-coded 空手道).
- [x] 22.0.5 Runes (2026-12-16): `instances/dojodesk/config.json` v2.0.0 holds the kyu/dan list (9 kyu → 1 kyu, Shodan → 5 dan; each names a `belt` key for `--dd-belt-*`, no hex), features (multi_branch, belt_system, news, events, wealth_tapestry, member_payments, inactivity on; public_registration off) and MVP nav; roles owner/manager/student. The engine reads Runes, not config.json, so new `scripts/apply_vessel_runes.py <slug> [--dry-run]` copies features + `belt_ranks` into the Runes (validated, other Runes kept); new `vessel_engine/belt_ranks.py` (`get_belt_ranks`, `get_belt_rank`, default colour list when Runes have none); `tests/test_belt_ranks.py` (15). Applied to the local DB. **Production:** run `python scripts/apply_vessel_runes.py dojodesk --dry-run`, then without it, when DojoDesk is released. The existing `/belt_system` routes still use their hard-coded colour list: switch them to `get_belt_ranks` in 22.3.1.

### 22.1 Branches (dojos inside one vessel) — engine
- [x] 22.1.1 Schema (2026-12-16): new module `vessel_engine/modules/multi_branch/` (registry entry, dojo archetype): `{p}_branches` (name, unique slug, federation, city, logo_path, watermark, active; deactivated, never deleted), `{p}_branch_members` and `{p}_branch_staff` (both keyed by `{p}_clients.id`, since staff have client rows too: keeps every key in the vessel DB). `db.py` CRUD, `membership.py` links, `validation.py`, `MODULE.md`; 19 tests. Not yet enabled on the local DojoDesk DB: see 22.2.0.
- [x] 22.1.2 Access (2026-12-16): `multi_branch/access.py` (owner sees/runs all active dojos; staff = `manager`/`stage_manager` by real identity type run their `branch_staff` dojos and also see where they train; others see where they train), `web.py` (current dojo from session `branch:<slug>`, else first allowed; `require_branch_manager` 403), routes `GET /api/branches/mine`, `POST /branch/switch` (403 across dojos, safe `next`), `branch_context` in every page while the feature is on (`renderer.py`). 37 module tests. Found: `/api/person/create` accepts only student/teacher/stage_manager, not `manager`: decide in 22.2.3 how DojoDesk Admin maps (likely `stage_manager`).
- [ ] 22.1.3 Owner screen: create/edit/deactivate dojos, assign staff to dojos. Activity log entries.

### 22.2 Users and roles
- [x] 22.2.0 Local `dojodesk.db` initialised (2026-12-16): backup `backups/dojodesk/dojodesk_before_init_20261216.db`, `init_tenant_db('dojodesk','dd')` (additive), `enable_module.py dojodesk multi_branch`. Local QA data: `zz-qa-dd-owner@example.com` (owner), `zz-qa-dd-student@example.com` (student in both), dojos "Demo Karate" / "Demo Jojutsu" (platform DB backup `backups/kotodama_before_dd_qa_20261216.db`). Production: same check before the DojoDesk release.
- [x] 22.2.0b DojoDesk layout (2026-12-16): `base.html`, first `dashboard.html`, `components.css`, `layout.css`, `nd-mode.css`, `static/js/dojodesk.js`; `tests/test_dojodesk_templates.py` (templates compile, no hex outside tokens, every `var(--dd-*)` defined). Chrome: desktop, phone layout, drawer, ND, student view. Fixed: watermark wrapped into two columns. CSRF now enforced for dojodesk (`DEFAULT_ENFORCED_VESSELS` in `shared_backend/utils/csrf_guard.py`; if production sets `CSRF_ENFORCED_VESSELS` itself, add dojodesk there too). The old generic dojo pages (members, belt_system, schedule…) still render through the forge templates without their Tailwind, so they look broken until replaced; they are not linked.
- [x] 22.2.0c **Generic staff role in the engine (Alex, 2026-12-16), done 2026-12-16:** new `vessel_engine/staff_roles.py` is the one list: `ADMIN_TYPES = {manager, stage_manager}`, `is_admin_type`, `is_admin(identity, original_type)`, `ROSTER_TYPES`, `admin_identity(tenant)`. `manager` now has every right `stage_manager` had: `require_sm_access`, the role-preview switch, `/api/person/create` and the other roster role lists (owner-only to add, like before), class tracker, self check-in, attendance sheet, showcases, comms inbox, staff seat exemption, enrolment and schedule lists, roster level "Admin", "message the admin" lookup. Owner roster rows use `admin_identity`: `stage_manager` only in a vessel whose roster already has it (locally only ImprovazApp; BigYes's roster already stores `manager`), otherwise `manager`. Tests: `tests/test_staff_roles.py` (12); multi_branch HTTP tests now use `manager`; three owner-row tests now expect `manager` in a new vessel. Local `dojodesk.db`: the two admin rows converted to `manager` (backup `backups/dojodesk/dojodesk_before_manager_20261216.db`). **At the DojoDesk release:** run the same on production (`UPDATE dd_clients SET identity='manager' WHERE identity IN ('stage_manager','owner')`) after a backup. Left as is on purpose: the theatre landing (a `stage_manager` signing in lands on Performers), schema defaults and docstrings in the activity/callboard tables, the CSV importer's `sm` shortcut. Later, separately: rename engine-internal `sm` names (`require_sm_access`, `is_sm_user`, `view_as_sm`).
- [x] 22.2.0d **Faithful port of the real DojoDesk UI (Alex, 2026-12-16: "port faithfully"; the 22.2.0b layout was a loose redesign and is replaced).** Source = `~/Documents/Coding/Old projects/dojodesk-old/app/templates` (= github `alexholmesv/dojodesk` main, the code behind dojodesk.onrender.com). Ported: `shared/base.html` → `base.html` + `static/css/dojodesk.css` (original rules, `--dd-` prefix, hex → tokens) + `static/js/dojodesk.js`, `dojodesk-pickers.js` (flatpickr); `shared/macros.html` → `macros.html` (`avatar_img`, `grade_badge` with belt tokens, `dd_ready` = ported pages); `shared/dashboard.html` → `dashboard.html` + `dojodesk-dashboard.js`, data from new `vessel_engine/dojo_dashboard.py` (grade from latest promotion + Runes ranks, belt distribution of the current dojo for staff; finance/passport/events/news cards show their original empty states until 22.4–22.6); `auth/login.html` → `login.html`; `forgot_password.html`, `reset_password.html` in the same card. `tokens.css` = original palette value for value. Engine: Runes key `archetype_templates` (false = no shared archetype templates; an unported page is 404, never an unstyled screen), carried by `scripts/apply_vessel_runes.py`; DojoDesk config.json sets it false (applied locally; **production: run `apply_vessel_runes.py dojodesk` at the release**). Old-page audit and staff-only gates: see SESSION_STATE. Tests: `tests/test_dojo_dashboard.py`, `tests/test_dojodesk_templates.py` (extended). **Rule from now on: every DojoDesk screen in 22.2.1–22.7 starts by porting the original template for it** (list in `DOJODESK_DESIGN.md`, "Ported so far").
- [x] 22.2.0e **English, Spanish, Catalan (Alex, 2026-12-16: "this app in particular needs to be working in English, Spanish, and Catalan").** `scripts/i18n/dojodesk_catalog.py` (every DojoDesk string, ES + CA; 33 taken from the old app's catalogs) → `scripts/i18n/build_dojodesk_catalogs.py` writes `instances/dojodesk/translations/{es,ca}` (.po + .mo). Switcher order English, Español, Català; engine sign-in/reset messages shown via `_(error)`. `allow_multilang: true` in config.json, carried by `apply_vessel_runes.py` (now also copies `allow_multilang`). Test: `tests/test_dojodesk_i18n.py`. **Every later DojoDesk step adds its strings to the catalog in the same change.** 2026-12-17 (Alex: "make it karate English and Spanish"): the engine's theatre-flavoured password messages are reworded in karate terms for DojoDesk in EN/ES/CA (`DOJO_VOICE`, English via `translations/en`); the engine's own wording is unchanged for the theatre vessels.
- [x] 22.2.1 Profile fields (2026-12-17): `vessel_engine/db/member_profile.py` adds `date_of_birth`, `address`, `emergency_contact`, `emergency_phone` to `{p}_clients` (generic, additive `ensure_schema`, run on first use; also adds the soft-delete columns a fresh table lacks) + validation (`clean_profile`: name required, lengths, birth date 1900..today). SECURITY.md needs no encryption for these, only access control: shown to the member themself (and staff from 22.2.2).
- [x] 22.2.2 Members list per dojo (2026-12-19), faithful port of `admin/users_list.html`: `members_list.html`, `dojodesk-members.js`, data in `vessel_engine/dojo_members.py`, `GET /members` (dojo branch) and `POST /members/<id>/active`. Lists who trains in or runs the current dojo; search (ignores accents), grade (incl. no grade) and status filters. Only for people who run the current dojo (owner, or admin assigned to it): others get 403 and no Members link. Active/inactive is one flag per person, so it counts in all their dojos (per-dojo inactivity: 22.7). Left for their own steps: New Member + member page (22.2.3), CSV + bulk upload (22.2.5), fee filter/badge/revenue (22.6). Engine fixes: `/members/<id>` and `/trainers/<id>` (and `/trainers/new`) were open to any signed-in user, now admin staff only; the current grade is the newest promotion by date (was highest random id).
- [ ] 22.2.3 Add/edit/deactivate member; set role (owner → manager → student, never upward for yourself); add a member to a second dojo.
- [x] 22.2.4 Own profile pages (2026-12-17), faithful ports of the original `student/profile.html`, `profile_edit.html`, `change_password.html`: `/profile`, `/profile/edit` (GET/POST), new `/profile/password` (GET/POST), handed to `vessel_engine/dojo_profile.py` for dojo vessels (other vessels still go to `/settings`). Password checks shared with `/api/profile/change-password` via new `vessel_engine/own_password.py`. Photo uses the existing Supabase upload path (`upload_avatar`); **without Supabase env vars (this Mac) the page says uploads are not available** — check on Render that `SUPABASE_URL`/`SUPABASE_SERVICE_KEY` are set before release. Inactivity button (22.7), events attended (22.5), validation/diploma (22.3.2) hidden until built. Checked in Chrome 2026-12-17 (student): desktop, phone 390px, ND, EN/ES/CA; fixes: date picker month/day names now follow the page language (flatpickr l10n es / cat, week from Monday), ND primary button on vivid cards made visible. Tests: `tests/test_dojo_profile.py`. EN/ES/CA strings in the catalog (old app's "Last name" = "último" fixed to Apellidos/Cognoms).
- [ ] 22.2.5 Excel/CSV import and export of members via `routes/roster_io.py` (check column format against the old bulk upload).

### 22.3 Belts
- [ ] 22.3.1 Promotion with kyu/dan rank list from Runes, awarded date, awarded by; history per member (reuse `record_promotion` / `get_belt_promotions`). Per dojo (a member can hold a different grade in karate and jojutsu).
- [ ] 22.3.2 Validation (validated by/at) and diploma upload (Supabase storage, private).
- [ ] 22.3.3 Belt overview: members by grade per dojo; current belt badge on profile and lists (colours from tokens).

### 22.4 News and announcements — new engine module `news`
- [ ] 22.4.1 Module scaffold + schema `{p}_news_posts` (branch, title, body, header image, pinned, published_at, author). Tests.
- [ ] 22.4.2 Staff: create/edit/pin/delete posts (sanitised rich text or markdown), header image upload.
- [ ] 22.4.3 Feed for members (pinned first) + post page; dashboard card with latest posts.
- [ ] 22.4.4 Comments (`{p}_news_comments`) and emoji reactions (`{p}_news_reactions`, one per emoji per user); staff can delete comments.

### 22.5 Events with RSVP — new engine module `events`
- [ ] 22.5.1 Schema `{p}_events`, `{p}_event_registrations` (rsvp, attended, paid, free), `{p}_event_costs`. Tests.
- [ ] 22.5.2 Staff: create/edit events (paid/free, fee, location, expected attendance), cost items, cost per attendee.
- [ ] 22.5.3 Student RSVP + list of upcoming/past events.
- [ ] 22.5.4 Roster: mark attended / paid / free; CSV export. Event income and costs flow into the Wealth Tapestry.

### 22.6 Monthly fees and finances (owner + `can_view_finances` only)
- [ ] 22.6.1 Check existing member payments + Wealth Tapestry against the old monthly grid (who paid which month); fill gaps only.
- [ ] 22.6.2 Monthly fee grid per dojo: mark paid/unpaid, amount captured at payment, method; respects inactivity "will not pay".
- [ ] 22.6.3 Manual expenses with "recurrent" reminder; finance overview (income, expenses, balance per month) + CSV.

### 22.7 Inactivity periods
- [ ] 22.7.1 Schema + student screen (add/delete period, reason, still pays) + staff view on member profile and in the fee grid.

### 22.8 Close
- [ ] 22.8.1 Demo seed script (two demo dojos, demo members/belts/news/events/payments; `@example.com` only).
- [ ] 22.8.2 Language walk-through EN/ES/CA of every screen (catalogs exist since 22.2.0e; each step adds its own strings). No Japanese (Alex: EN, ES, CA).
- [ ] 22.8.3 Browser walk-through as owner, manager, student: standard, ND, 390px. Fix what is found.
- [ ] 22.8.4 Docs (module MODULE.md files, DOJODESK_DESIGN.md), then release with the GIT_WORKFLOW section 4 steps.
- [ ] 22.9 Later (not MVP): WhatsApp connection (design with Alex first), HDKI passport, billing plans.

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
