# promotions

Staff-defined prizes that students win by spending Yes-And points on a **random draw**. Phase 17. Archetype: performing_arts_school (Improvazilla). Gated feature id: `promotions`.

## Status
Built: 17.1 schema/DB, 17.2 draw service, routes + student Redeem page, win notices (inbox + vessel-styled email, EN/JA), 17.5 maintainer page `/promotions` (Backstage "Prizes", SM only). Enable per vessel: `python scripts/enable_module.py improvazilla promotions` (production too).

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
`python -m pytest vessel_engine/modules/promotions` (74 tests)


## Weekly limit (2026-11-20)
One draw per student per rolling 7 days (`DRAW_COOLDOWN_DAYS`), checked in `redeem_random` and again atomically inside `_try_claim`. Refusal: `WeeklyLimitError` / HTTP 429 `weekly_limit` with `next_draw_at` (UTC). `GET /api/my/prizes` returns `can_draw` + `next_draw_at`. Accounts whose email domain is in `TEST_EMAIL_DOMAINS` (`example.com`) are exempt so the flow can be tested repeatedly. Tests: `tests/test_weekly.py`; `tests/conftest.py` exempts the suite's fake domains elsewhere.

## Win notices & i18n (2026-11-23)
`notify.notify_win` translates every string by msgid via flask_babel `gettext` in the winner's own request locale (JA when the student browses in Japanese); `promo_win.html` takes pre-translated context only. New copy must be added to `improvazilla_ja.py` (a JVn block) and `messages.pot`; `test_notify.py` fails if a win-notice msgid has no ja entry. Maintainer page: `templates/promotions.html` + `static/js/promotions-admin.js` (vessel); tests in `tests/test_maintainer_page.py`.
