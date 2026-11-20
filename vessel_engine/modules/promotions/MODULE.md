# promotions

Staff-defined prizes that students win by spending Yes-And points on a **random draw**. Phase 17. Archetype: performing_arts_school (Improvazilla). Gated feature id: `promotions`.

## Status
17.1 (schema/validation/DB) and 17.2 (draw service) built. Routes, UI, email/inbox and registry entry are NOT built yet (see MASTER_PLAN Phase 17).

## Rules
- Students never choose a prize. `redeem.redeem_random` draws uniformly from active promotions with `cost <= balance`, in stock, and (for `once`) not already won; it spends that promotion's cost.
- Spendable balance = `{p}_clients.points`. Lifetime earned = balance + SUM(redemption.cost) (`db.lifetime_points`).
- Redemptions store a snapshot (title, badge, icon, cost), so history survives edits/deletes of a promotion.
- Points deduction, redemption insert, stock and once-limit checks are one transaction (`redeem._try_claim`).
- All student/staff-facing copy is improv-voice (funny) and goes through i18n (EN + JA).

## Tables
`{p}_promotions` (id, title, badge, description, icon, cost, limit_type once|repeat, stock NULL=unlimited, active, created_at)
`{p}_promotion_redemptions` (id, promotion_id, client_id, title, badge, icon, cost, created_at)

## Public API
`db`: ensure_schema, get/list/create/update/set_active/delete_promotion, list_redemptions, redemption_count, total_spent, lifetime_points
`redeem`: prize_pool, redeem_random; errors NotEnoughPointsError, NothingToWinError, UnknownStudentError (`.code`)

## Tests
`python -m pytest vessel_engine/modules/promotions` (35 tests)


## Weekly limit (2026-11-20)
One draw per student per rolling 7 days (`DRAW_COOLDOWN_DAYS`), checked in `redeem_random` and again atomically inside `_try_claim`. Refusal: `WeeklyLimitError` / HTTP 429 `weekly_limit` with `next_draw_at` (UTC). `GET /api/my/prizes` returns `can_draw` + `next_draw_at`. Accounts whose email domain is in `TEST_EMAIL_DOMAINS` (`example.com`) are exempt so the flow can be tested repeatedly. Tests: `tests/test_weekly.py`; `tests/conftest.py` exempts the suite's fake domains elsewhere.
