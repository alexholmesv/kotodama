# Module: showcases (Phase 16)

Units of a class, eligibility for the end-of-unit showcase, sign-up and light gamification.
Gated (`feature_enabled(tenant, 'showcases')`), default on, offered only to `performing_arts_school`.
Enable locally: `source venv/bin/activate && python scripts/enable_module.py improvazilla showcases`, then restart.

## Rules (Alex, 2026-11-19)
- A unit is a date range of one class (units of a class may not overlap) with a requirement: `percent` (default 70, rounded UP) or fixed `sessions`.
- Attended = present or late. Total = non-cancelled sessions in the range; future weekdays are projected from the class weekday.
- Status: `eligible` / `can_qualify` / `cannot_qualify`. Staff can override a student to eligible.
- One showcase per unit (date optional = TBA, venue, notes, sign-ups open/closed). Only eligible students may sign up (even while the date is TBA); they may withdraw until staff close sign-ups.
- Points: streak of 3 consecutive attended unit sessions = +5; becoming eligible = +20; each once per student and unit; never clawed back; override notifies but gives no points.
- Eligible notice = inbox message (English only) + derived dashboard banner (nothing stored).

## Code map
| File | Role |
|---|---|
| `config.py` | MODULE_ID and gamification constants |
| `eligibility.py`, `progress.py` | pure rules; session dates and per-student progress |
| `db.py`, `showcase_db.py` | units; showcases, sign-ups, overrides, awards (4 tables, `delete_unit_children` keeps awards) |
| `hook.py`, `service.py`, `notify.py` | roll-call hook (called from `db/attendance_state.set_attendance`, never breaks attendance), awards, inbox message |
| `signup_service.py`, `overview.py`, `summary.py` | sign-up/withdraw/override rules; staff overview and student cards; class-summary block |
| `dashboard.py`, `routes_dashboard.py` | Showcases page (`/showcases`, Stage menu) + `/api/showcases/overview`: class cards with units; staff edit, teachers read-only |
| `routes.py`, `routes_showcase.py` | unit routes; showcase, sign-ups, override, `/api/my/showcases`, signup/withdraw |

## Vessel UI (instances/improvazilla)
Unit editor box (`_showcase_units_editor.html`, `showcase-details.js`), class summary + Attendance badges (`showcase-badges.js`),
student cards on Profile (`_showcase_student.html`) and ND flow "My showcases" (`_nd_student_home.html`). Styles: `showcases.css`.

## Tests
`modules/showcases/tests/` (eligibility, progress, db, service, summary, routes). Student pages are verified in Chrome (the test vessel does not use the Improvazilla templates).

## Added 2026-11-19 (late)
- Student `/api/my/showcases` = `my_showcase_overview`: `{enabled, cards, summary:{attended, signed_up, points}, past}`; attended = signed up and show date <= today; `enabled` false hides the student section.
- Vessel: `showcases.html`, `showcases-page.js`, ND `_nd_showcases_home.html` + `nd-steps.js` + `nd-showcases.js`; ND tooltip `_nd_tip.html`.
- Seed/cleanup: `scripts/seed_showcases.py`.
