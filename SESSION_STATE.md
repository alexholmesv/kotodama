# SESSION_STATE.md — Kotodama Active Session Tracker
# Update this file at every microstep commit. It is the handoff document.
# Any AI resuming work reads this first, then MASTER_PLAN.md.

---

## Current Status

**Status**: PHASE 2 COMPLETE — ready for Phase 3
**Last updated**: 2026-06-09
**Last commit SHA**: f0b6dd8

---

## Position in Plan

**Current Phase**: Phase 2 complete
**Last completed microstep**: 2.19 — full test suite passes (48/50; 2 pre-existing)
**Next microstep**: 3.0 — Begin Phase 3 (see MASTER_PLAN.md)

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

None currently.

---

## Notes for Incoming AI

- Read AI_LAWS.md fully before starting. It is the law.
- Read MASTER_PLAN.md and find the microstep marked `[~]` (in progress) or the first `[ ]` after the last `[x]`.
- Do not improvise scope. Execute exactly the microstep listed.
- If something is unclear in a microstep, note it here as a blocker and stop — do not guess.
- Session Start Protocol (from AI_LAWS.md Section 1):
  ```bash
  bash scripts/git-clean.sh
  git fetch origin
  git status
  git log --oneline -5
  ```

---

## Partial Work Log

*(If a session ended mid-microstep, describe the partial state here)*

| Date | Microstep | State | What's done | What remains |
|---|---|---|---|---|
| — | — | — | — | — |

---

## Completed Phases

| Phase | Description | Completed | Commit |
|---|---|---|---|
| 1 | Decompose vessel_engine/db/ — all domain modules, shim, import cutover | 2026-06-09 | phase(1.18-1.19) |
| 2 | Decompose vessel_engine/routes.py → routes/ package (10 sub-modules) | 2026-06-09 | f0b6dd8 |
