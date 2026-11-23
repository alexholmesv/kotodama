# trophy_scheme

Points-bearing trophy catalog for the performing-arts archetype (Improvazilla). Phase 18.2/18.3.

- **One catalog:** `config.py::TROPHIES` (slug, name, description, unique icon, points, metric, target). The awarding code, and later the Backstage trophies page and the student "up for grabs" strip, read this list only.
- **Awarded once:** `service.award_trophies(tenant, client_id)` inserts into `{p}_trophies` with `INSERT OR IGNORE` on `UNIQUE(client_email, slug)`; points are added only when that insert created a row. Never taken back. `points_awarded` is stored on the row.
- **Passes:** up to 3, because trophy points raise lifetime points and can unlock a milestone trophy (Rising Star 50, Improv Adept 150, Improv Master 300; they award 0).
- **No backfill:** `db.ensure_baseline` runs once (at enable, via `run_migrations`, or lazily on first award) and records every trophy each existing student already qualifies for in `{p}_trophy_baseline`; those are skipped forever. Students added later are not baselined.
- **Metrics** (`metrics.py`, each fail-soft): classes attended (present/late), best streak (consecutive non-cancelled sessions of ONE class; absence or unmarked past session resets; today's unmarked session is pending), Iron Attendance (rolling 3 months, started attending at least 3 months ago, at least `MIN_IRON_SESSIONS` = 6 sessions, none missed), showcases attended, Showcase Trio (3 in a row in a unit, from the showcase streak award), challenge counts, lifetime points (balance + promotions spent), Perfect Attendance (term, existing function).
- **Hooks:** `hook.after_roll_call` (called from `db/attendance_state.set_attendance`, after the showcases hook); `hook.award_if_enabled` (first lines of the shared `_check_and_award_trophies`: when the module is on it REPLACES the classic BigYes loop, so no trophy is awarded twice, once without points). Both no-op when the module is off and never raise.
- **Showcases:** when this module is on, the showcase streak award is still recorded but pays 0; the Showcase Trio trophy (10) replaces the old +5.
- **Enable:** `python scripts/enable_module.py improvazilla trophy_scheme` (local and production; stored in the DB, a push does not do it).

Not built yet (see MASTER_PLAN Phase 18): exclusive trophies (18.4), student Trophies section with "up for grabs" (18.5), Backstage `/backstage/trophies` page (18.6), self check-in (18.7), Front Row (18.8), Japanese catalog strings for trophy names/descriptions (18.6/18.9).
