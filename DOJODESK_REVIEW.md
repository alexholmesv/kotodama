# DojoDesk → Kotodama: code review and MVP gap analysis (2026-12-16, Claude Code, mac2021)

Development only. Source reviewed: `github.com/alexholmesv/dojodesk` (private, 11 commits,
last 2026-05-22, `db72d2a`) and Alex's local copy `~/Documents/Coding/Old projects/dojodesk-old`
(same commit + one uncommitted CHANGELOG v0.22 entry and a local SQLite DB).

---

## 1. What DojoDesk is today

Standalone Flask 3 app: Flask-SQLAlchemy + Alembic, Flask-Login, Flask-WTF, Flask-Babel
(EN / ES / CA / JA), pandas + openpyxl for Excel import/export, Render + Postgres.
~11,400 lines of Python + templates, 6 blueprints, 13 models.

| Area | What it does | Where |
|---|---|---|
| **Multi-dojo** | `Tenant` = one dojo (name, slug, federation, city, logos). Senseis linked to several dojos through `sensei_dojo`; dojo switcher in the nav. | `models.py`, `main.py /switch/<slug>` |
| **Roles** | superadmin ("KamiSama") → sensei (all assigned dojos, finances) → admin (members, grades, news, events; no finances) → student. Nobody raises their own role. | `PERMISSION_MATRIX.md`, `models.py` |
| **Users** | Profile (name, DOB, phone, address, emergency contact, about, avatar), monthly fee, active flag, `is_owner` + plan (billing, informational). Create, edit, deactivate, delete, bulk upload (Excel), CSV export. | `admin.py /users/*` |
| **Grades / belts** | Kyu/dan list 9 kyu → 5 dan, belt colours. Grade stored **on the user** (current grade only, no history): awarded date, awarded by, validated by/at, diploma upload. | `models.py` `GRADES`, `user_detail.html` |
| **News** | Posts with header image, pin, publish date; student comments and emoji reactions. | `news.py`, `admin.py /news/*` |
| **Events** | Seminars/gradings: date, location, paid/free + fee, HDKI-passport flag, RSVP, attended, paid, per-event cost items, cost per attendee, roster export. | `admin.py /events/*`, `student.py` |
| **Finances** (sensei only) | Monthly payments per student per month (mark paid/unpaid), manual expenses (recurrent warning), event income/costs, overview + CSV. | `admin.py /finances/*`, `finance_overview.html` (1,282 lines) |
| **Inactivity periods** | Student marks holidays/absence, with "still pays" flag. | `student.py /inactivity/*` |
| **HDKI Passport** | Printable passport page of attended passport events. | `shared/passport.html` |
| **Superadmin panel** | Create dojos, assign senseis, members per dojo, exports per dojo/federation. | `superadmin.py` |
| **UI** | Dark purple/indigo theme, bottom pill nav on mobile (v0.21), dropdown drawer (v0.22, uncommitted). | `shared/base.html` (725 lines, CSS inline) |

Not present: WhatsApp, email sending, password reset, class schedule, attendance per class
(attendance is per event only).

## 2. Code review findings

**Security**
- `seed_production.py` hard-codes Alex's real superadmin email **and a plain-text password**, in git
  history. The repo is private (anonymous API = 404), but **rotate that password anywhere it is still
  used** (old Render app, any reuse). Do not carry the file into Kotodama.
- Default secrets in code: `SECRET_KEY` fallbacks in both `config.py` and `app/config.py`,
  `superadmin123` / `changeme123` seeded accounts, `render.yaml` default admin password.
- Public self-registration exists (`/register/<slug>`); links were only hidden from the nav for production.
- Uploads (avatars, diplomas, logos, header images) go to local disk; on Render free tier they are lost on deploy.

**Structure / AI_LAWS**
- `admin.py` 1,445 lines, `finance_overview.html` 1,282, `dashboard.html` 837, `base.html` 725:
  all far over the 400-line limit; many routes over 50 lines.
- Two config files (`config.py`, `app/config.py`), a `templates.zip`, `.bak` templates, a stray
  `{app/{blueprints,models,static}` folder, `cv.html` inside `blueprints/`, committed `.coverage`.
- `DojoFinance` model is dead (comment says it can be dropped).
- Hex colours and belt colours hard-coded in Python (`BELT_COLORS`) and inline CSS: breaks one-file reskinning.
- "HDKI" and the `ranaikarate` slug are hard-coded in templates (client-specific logic in product code).
- No ND mode, no 390px review discipline (though v0.21/0.22 did mobile work).

**Worth keeping (ideas, not code)**
- Permission matrix (clear and sensible).
- Grade validation flow (awarded by / validated by / diploma).
- Event RSVP → attended → paid workflow and cost-per-attendee.
- News with pin, comments, reactions.
- Inactivity periods with "still pays".
- Translations: the `.po` files (EN/ES/CA/JA) can seed the new vessel's catalogs.

## 3. What is in Kotodama today for DojoDesk

- Vessel `dojodesk` is registered (`kotodama.db`: archetype `dojo`, prefix `dd`).
- `instances/dojodesk/` (submodule, detached HEAD `29dd748`, **remote has only `main`, no `staging`**):
  an older raw copy of DojoDesk's templates (admin/, auth/, student/, superadmin/, shared/) with
  Phase 6.5 token work. These templates call DojoDesk endpoints and SQLAlchemy objects that do not
  exist in Kotodama, which is why the vessel was "blocked / needs reimport". `dojodesk.db` holds only
  `dd_activity_log`: **no member data to lose**.
- `templates_forge/dojo/`: a generic dojo archetype (dashboard, members, belt_system, schedule,
  financials, settings) with a colour-belt list (White → Black), not kyu/dan.
- Engine already has: persons + per-vessel identities (owner / manager / teacher / student,
  `can_view_finances`, `is_owner`), `{prefix}_clients`, classes + enrollments + attendance + roll call,
  belt promotion history (`record_promotion`, `get_belt_promotions` in `vessel_engine/db/schedule.py`),
  inbox messaging, callboard email blasts, Wealth Tapestry, member/class payments, activity log,
  password reset, ND mode, i18n tooling, KamiSama/Scrying Pool.
- Module stubs `belt_system`, `messaging`, `payments`, `attendance`, `scheduling` are 14-line
  placeholders; the real logic lives in `vessel_engine/db/*` and `routes/*`.

## 4. Mapping DojoDesk → Kotodama

| DojoDesk | Kotodama | Gap |
|---|---|---|
| superadmin / KamiSama | KamiSama + Scrying Pool | none (drop `superadmin.py`) |
| Tenant (dojo) | Vessel **or** a "dojo" inside one vessel | **decision needed** (Q1) |
| sensei (multi-dojo) | identity `owner`/`manager` with `can_view_finances`, one identity per vessel | fits if dojo = vessel |
| admin | identity `manager` without finances | none |
| student | identity `student` + `dd_clients` row | profile fields (DOB, address, emergency contact) |
| Grade on user | belt promotion history + configurable rank list | kyu/dan rank list in Runes, validation + diploma fields |
| News + comments + reactions | nothing equivalent (callboard = email blast, inbox = DMs) | **new engine module** |
| Events + RSVP + cost items | classes/sessions are recurring; showcases are improv-specific | new `events` module (or later) |
| Monthly payments, expenses | member payments + Wealth Tapestry | mostly there; check monthly grid UX |
| Inactivity periods | nothing | later |
| HDKI passport | nothing | later, client-specific |
| Excel bulk upload / CSV export | `routes/roster_io.py` | check format |
| EN/ES/CA/JA | babel per vessel | add ES/CA catalogs |
| WhatsApp | nothing | later (Alex) |

## 5. Proposed MVP (to confirm with Alex)

Must have: sign-in (no public registration), user management with the four roles, belt management
(kyu/dan, promotion history, who awarded it), news & announcements, mobile-first DojoDesk design,
ND mode, EN + ES (+ CA/JA?), import of existing members.
Later: events + RSVP, finances screens, inactivity, passport, WhatsApp.

Open questions are listed in SESSION_STATE START HERE until answered; the phase goes into MASTER_PLAN
(Phase 22) once Alex has chosen.
