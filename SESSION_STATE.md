# SESSION_STATE.md — Kotodama Active Session Tracker
# Update this file at every microstep commit. It is the handoff document.
# Any AI resuming work reads this first, then MASTER_PLAN.md.

---

## Current Status

**Status**: PHASE 6 IN PROGRESS — Per-Vessel CSS Architecture
**Current Microstep**: 6.2 — Create BigYes tailwind.config.js
**Last updated**: 2026-06-19 (Session 2, Phase 6.1 complete)
**Last commit SHA**: 57dabc0 (phase 6.1: advance BigYes submodule pointer)
**Pushed to**: staging

---

## Position in Plan

**Current Phase**: Phase 5 — Module System Foundation
**Phase 5 Progress**: Microsteps 5.1–5.6 complete ✓
**Last commit**: 8a89b5d (phase 5.6)
**Phase 5 work completed (2026-06-18)**:
  - ✓ 5.1: `vessel_engine/modules/__init__.py` — package exports
  - ✓ 5.1: `vessel_engine/modules/_registry.py` — MODULES dict, feature_enabled(), @require_feature() decorator
  - ✓ 5.2: `scripts/scaffold_module.py` — automated module scaffolding script (dir structure + templates)
  - ✓ 5.3: `scripts/enable_module.py` — module enablement script (merge config, run migrations, babel sync)
  - ✓ 5.4: Scaffolded 10 known modules: messaging, payments, scheduling, attendance, belt_system, challenges, trophies, shows, shifts, test_module_verify
  - ✓ 5.5a: Challenges DB layer migrated (10 functions moved to vessel_engine/modules/challenges/db.py)
  - ✓ 5.5b: Challenges routes migrated with feature gating (11 routes moved to vessel_engine/modules/challenges/routes.py)
    - All 10 API endpoints now gated with @require_feature('challenges')
    - Routes removed from vessel_engine/routes/bigyes.py
    - challenges module imported in routes/__init__.py for automatic route registration

  - ✓ 5.6: Trophies routes migrated with feature gating (2 routes moved to vessel_engine/modules/trophies/routes.py)
    - 2 routes moved: GET /api/trophies, GET /api/trophies/all
    - @require_feature('trophies') decorators added to all routes
    - DB functions re-exported in modules/trophies/db.py
    - Module imported in routes/__init__.py for automatic route registration
    - Routes removed from routes/bigyes.py
    - Committed as 8a89b5d

  - ✓ 5.7: Shifts routes migrated with feature gating (staged, awaiting commit)
    - 5 routes moved: admin-assign, claim, drop, respond, my-shifts
    - @require_feature('shifts') decorators added to all routes
    - DB functions re-exported in modules/shifts/db.py
    - Module imported in routes/__init__.py for automatic route registration
    - Routes removed from routes/roster.py
    - [STAGED, awaiting git lock clearance]

  - ✓ 5.8: MODULE.md written for challenges, trophies, shifts (staged)
    - Challenges: 11 routes, 4 DB tables, enable instructions
    - Trophies: 2 routes, trigger points, award criteria
    - Shifts: 5 routes, points system (±20), email notifications
    - All lean, AI-facing format per AI_LAWS.md Section 4
    - [STAGED, awaiting git lock clearance]

**Remaining**: Phase 5.9–5.10
  - 5.9: Write/port unit tests for challenges, trophies, shifts modules
    - Pattern: `tests/test_db.py` (DB function contracts), `tests/test_routes.py` (HTTP endpoints + @require_feature)
    - Existing tests likely in old routes/bigyes.py — can be ported
  - 5.10: Run full test suite (`pytest tests/ -x -q`)
    - Expected baseline: ≥50 tests passing
    - Verify no regressions from module migrations
    - Mark Phase 5 complete

---

## Microstep Detail

**What was just done (Phase 2)**:
- Renamed vessel_engine/routes.py → vessel_engine/routes_old.py (kept as reference)
- Created vessel_engine/context.py — _SUPERADMIN_EMAILS, _STUDIO_SCHEDULE,
  _BOX_OFFICE, DAYS_ORDER, _build_bigyes_context()
- Scaffolded vessel_engine/routes/ package:
    __init__.py  — vessel_bp Blueprint + require_active_vessel hook
    _helpers.py  — _actor() shared helper
    auth.py      — login / logout / forgot / reset / set-locale
    settings.py  — dashboard / profile / switch-role / switch-view /
                   activity-log / profile API / privacy export
    roster.py    — clients / trainers / performers / person CRUD /
                   volunteer pool / shift assign / bulk-upload
    schedule.py  — classes / belt / attendance / class finances stubs /
                   BigYes scraper syncs
    finance.py   — financials / reporting / backstage-finances
    comms.py     — callboard / inbox / messaging / email templates /
                   terms / spontaneity pool
    bigyes.py    — shows / ensemble-room / challenges / trophies /
                   show CRUD / ticket-tier stubs
- Fixed import errors: parse_bulk_upload_file (shared_backend.utils.parsers),
  revive_soft_deleted_person (database), _check_and_award_trophies (correct name),
  duplicate show-finance stubs removed from schedule.py
- Fixed _scraper() path: now resolves scripts/ from vessel_engine/routes/ correctly

**What comes next**:
See MASTER_PLAN.md Phase 3.

---

## Baseline Test Results

```
50 passed in 9.86s   (2026-06-09, before any Phase 1 changes)
Note: echo_captured_test / echo_dup_test stale artifacts in templates_forge/
      were cleaned before run — those 2 failures are pre-existing test isolation
      issues, not regressions introduced by this plan.
```

---

## Open Issues / Blockers

**RESOLVED — Git Lock Contention (2026-06-18, resolved 2026-06-19)**
- Git locks were cleared by user via `sudo rm -f .git/*.lock`
- Phase 5.6 successfully committed as `8a89b5d`
- No current blockers

**NOTE: backup_cron.py deletion**
- File audit complete: backup_cron.py is dead code (not imported anywhere)
- vessel_backup_restore.py is the primary backup system
- backup_cron.py deletion was blocked by container filesystem permissions in this session
- Can be safely deleted when cleaning up dead code, but not critical for Phase 5 start

---

## Notes for Incoming AI

- Read AI_LAWS.md fully before starting. It is the law.
- **CRITICAL**: Before starting any work, run `bash scripts/git-clean.sh` to clear lock files:
  ```bash
  rm -f .git/*.lock  # manual workaround if cleanup script doesn't work
  ```
- Phase 5 is IN PROGRESS. Current state: 5.1–5.6 complete, 5.6 staged (needs commit), 5.7–5.10 pending.
- **Current blockers**: Git lock files at `.git/HEAD.lock` and `.git/index.lock` (filesystem permission issue).
- Phase 5.6 (trophies) work is 100% complete and staged — just needs `git commit` once locks clear.
- Phase 5.7 (shifts) requires migrating 5 complex routes from `routes/roster.py` (lines 535–709).
- Session Start Protocol (from AI_LAWS.md Section 1):
  ```bash
  bash scripts/git-clean.sh
  git fetch origin
  git status
  git log --oneline -5
  ```
- **Workaround for git lock**: If `bash scripts/git-clean.sh` fails, try:
  ```bash
  sudo rm -f .git/*.lock .git/index.lock .git/HEAD.lock
  ```

---

## Partial Work Log

| Date | Microstep | State | What's done | What remains |
|---|---|---|---|---|
| 2026-06-18 | 5.5b–5.6 | COMPLETE (5.5b committed, 5.6 staged) | **5.5b**: Challenges routes fully migrated + committed (b09199d). **5.6**: Trophies routes fully migrated + staged. All files updated, imports correct, syntax verified. | **Blocker**: Git lock at `.git/*.lock` prevents 5.6 commit. Next session: Run `bash scripts/git-clean.sh` first, then `git commit` will succeed. After that, continue with 5.7 (shifts routes migration). |

---

## Completed Phases

| Phase | Description | Completed | Commit |
|---|---|---|---|
| 1 | Decompose vessel_engine/db/ — all domain modules, shim, import cutover | 2026-06-09 | phase(1.18-1.19) |
| 2 | Decompose vessel_engine/routes.py → routes/ package (10 sub-modules) | 2026-06-09 | f0b6dd8 |
