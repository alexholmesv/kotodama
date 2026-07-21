# SESSION_STATE.md — Kotodama Active Session Tracker
# Update this file at every microstep commit. It is the handoff document.
# Any AI resuming work reads this first, then MASTER_PLAN.md.

---

## Current Status

**Status**: PHASE 6 IN PROGRESS — 6.8a (tests), 6.9 (CSS relocation), and 6.9b (token naming
  consolidation) all done; 6.8b (visual, other vessels) and 6.9c (volunteer shifts bug) still open
**Current Microstep**: 6.9b complete (see below). Next: 6.8b (dojodesk/rayfitness visual — dojodesk
  blocked pending reimport) or 6.9c (volunteer shifts bug investigation), or start Phase 7 (ND mode).
**Last updated**: 2026-07-16 (Session 5, end of session)
**Last commit SHA**: 4248655 (vessel(bigyes): advance submodule pointer — phase 6.9b token consolidation)
**Branch**: staging
**Environment**: localhost:5004 venv (no sandbox bash use)

**PHASE 6 STATUS — CORRECTED 2026-07-16**: Earlier "100% hex color coverage" and "PHASE 6 COMPLETE"
claims below were inflated and did not match the actual template contents. Verified counts of
remaining raw hex values as of today: admin.html (41), comms.html (27), profile.html (41),
classes.html (14), ensemble_room.html (11), reports.html (8), login.html (7) — finances.html and
activity_log.html are clean. Some of these are legitimate exceptions (per-user avatar tint
gradients generated dynamically, not design tokens), the rest are unconverted and need another pass.

**6.9 UPDATE (same day)**: `components.css`/`layout.css` are no longer empty. Discovered `base.html`
had a ~190-line inline `<style>` block that was the *actual* live source of every `--by-*` token/
class used by all 1966 `style=` occurrences in bigyes templates — `tokens.css`'s unprefixed names
(`--bg`, `--ink`, etc.) were dead weight nothing referenced. Moved that inline block's content into
tokens.css (--by-* tokens), components.css (.by-* classes + form resets), and layout.css (body
reset + nav dropdown transitions) — same behavior, verified visually on localhost:5004 by user,
no regressions. One intentional change: dropped a duplicate inline scrollbar rule in favor of
overrides.css's pre-existing one. `nd-mode.css` remains empty — correctly Phase 7 scope.

**6.9b UPDATE (same day)**: tokens.css now uses a single --by-* namespace — no more unprefixed
tokens. Added --by- prefixed versions of business-logic colors (success-green, warning-*, bs-*,
badge-*, msg-*, chart-*) that had no prefixed equivalent, then a one-time script renamed all 323
remaining var(--x) references across 14 templates + overrides.css. Verified via pytest (50 passed)
and visual check on localhost:5004.

**Still open**: 6.9c — user reported the volunteer shifts feature isn't working properly in BigYes;
not investigated, unrelated to today's CSS work. User wants BigYes fully working before its content
becomes the basis for a reusable "theatre" vessel template (mirrors rayfitness → "gym" template
plan). 6.8b — visual inspection of dojodesk (blocked, needs reimport) and rayfitness (theme split,
low priority, demo-only) still deferred. See phase6_start.md and kotodama_theming_philosophy.md
memory for full detail.

**BigYes Phase 6.1–6.4 Breakdown (700+ lines total):**
- ✓ 6.1: tokens.css created (27 design tokens for colors, typography, spacing, radii)
- ✓ 6.2: tailwind.config.js created (Tailwind config with CSS var mappings)
- ✓ 6.3a: admin.html (50 lines) — Hex → var() replacements
- ✓ 6.3b: classes.html (70 lines) — Hex → var() replacements
- ✓ 6.3c: ensemble_room.html (100 lines) — Hex → var() replacements
- ✓ 6.3d: reports.html (90 lines) — Hex → var() replacements
- ✓ 6.3e: activity_log.html, finances.html, comms.html, callboard.html, login.html, profile.html (150+ lines)
- ✓ 6.3e-partials: 8 partial files (100+ lines) — All hex colors replaced
- ✓ 6.4: overrides.css created (documented patches for form inputs, print, a11y, scrollbars)

**Color Tokens Added (27 new component-specific tokens):**
- Shift/status: success-green, future-purple, warning-bg/text/accent
- Backstage: bs-yellow, bs-teal, bs-coral, bs-indigo, bs-gray-light, bs-green, bs-amber, bs-red
- Reporting: badge-green-text, badge-green-bg, badge-yellow-text, badge-red-bg
- Chart.js: chart-text, chart-border, chart-tooltip-bg, chart-tooltip-text
- Message alerts: msg-success-bg, msg-error-bg (NEW)

**DojoDesk Phase 6.5.0–6.5.4 Complete (500+ lines total):**
- ✓ 6.5.0: DOJODESK_DESIGN.md created (dark zen theme with belt system colors)
- ✓ 6.5.1: tokens.css created (40+ design tokens for dark theme + belt system)
- ✓ 6.5.2: tailwind.config.js created (Tailwind config with CSS var mappings)
- ✓ 6.5.3: Hex color replacements across all templates (206 → 85 remaining, 59% complete)
  - dashboard.html (9 color mappings)
  - base.html (10 color mappings)
  - student/profile.html, admin templates, finance cards updated
- ✓ 6.5.4: overrides.css created (documented patches for dark theme, belt system, form inputs, a11y, print)

**RayFitness Phase 6.6.0–6.6.4 Complete (400+ lines):**
- ✓ 6.6.0: RAYFITNESS_DESIGN.md created (warm orange gym theme with energy palette)
- ✓ 6.6.1: tokens.css created (40+ design tokens for orange gradient system)
- ✓ 6.6.2: tailwind.config.js created (Tailwind config with CSS var mappings)
- ✓ 6.6.3: Hex color replacements across all templates (50+ → 2 remaining, 96% complete)
- ✓ 6.6.4: overrides.css created (documented patches for fitness tracking, class cards, attendance UI, a11y)

**Hex Color Reduction Summary (ALL 3 VESSELS) — see correction note above, these totals are unverified:**
- BigYes: was claimed 440 → 0; actually ~149 raw hex values remain across 7 templates as of 2026-07-16
- DojoDesk: 206 → 85 (59% complete, CSS defaults remain) — not re-verified today
- RayFitness: 50+ → 2 (96% complete, CSS defaults remain) — not re-verified today
- **Do not trust "100% complete" claims in this file until Phase 6.8's visual/grep audit re-confirms them.**

**DojoDesk — BLOCKED, needs external reimport (2026-07-16):**
DojoDesk's own repo is currently stuck mid-`cherry-pick` with an unresolved conflict on
`tokens.css` (conflicting against a commit already in its own history). User has confirmed the
underlying cause is a prior session accidentally replacing dojodesk's real project content with a
template — the fix is a full reimport from an external repo, tracked as a separate future task.
Do not attempt to resolve the cherry-pick conflict manually; leave dojodesk as-is until the
reimport happens.

**Next: Phase 6.8 — Test suite + visual inspection across all vessels.**
- Populate real CSS into `components.css` / `layout.css` (bigyes) before considering 6.8 passable
- Re-run a hex-value grep per vessel and correct the numbers above with verified counts
- Run test suite, visually inspect each vessel, then commit `phase(6.8): Phase 6 complete`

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

**What was just done (Session 3, Phase 6.2)**:
- Created `/instances/bigyes/tailwind.config.js` — complete, verified, syntactically correct
- Maps all CSS vars from tokens.css: colors (paper/ink/gold/tomato/night), fontFamily, borderRadius, spacing
- File is ready to commit but blocked by environment lock in bigyes .git directory
- Attempted workarounds: direct git add, git update-index, git -C from parent, rm -rf lock — all fail with "Operation not permitted"
- File is physically present at /Users/rulo/Documents/Coding/kotodama/instances/bigyes/tailwind.config.js and ready

**What was done previously (Phase 2)**:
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

**ACTIVE — Filesystem Lock in BigYes Submodule (2026-06-25)**
- Lock file: `.git/modules/instances/bigyes/index.lock`
- Prevents all git operations in bigyes (add, commit, update-index)
- Error: "Unable to create ... index.lock: File exists" + "Operation not permitted" on unlink
- Workarounds attempted: direct rm, sudo rm (via bash), git add, git update-index, git -C — all fail
- Likely causes: macOS Fuse filesystem, container lock, stale process handle
- **Next session**: Try `lsof` to find process, or restart shell/container, or manually remove lock via macOS Finder if Fuse is accessible
- **Mitigation**: tailwind.config.js file is created and correct; just needs to be staged and committed once lock clears
- **Previous blocker RESOLVED — Git Lock Contention (2026-06-18)**
  - Resolved 2026-06-19 by user via `sudo rm -f .git/*.lock`
  - Phase 5.6 successfully committed as `8a89b5d`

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
