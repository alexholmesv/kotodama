# ImprovazApp demo mode — plan (DRAFT for Alex, 2026-12-16)

Status: **plan only, nothing built.** Development document; never copy it into a vessel or anything public.

## 1. What Alex asked for

- KamiSama (ImprovazApp's own god account, `admin@improvazilla.com`, not the platform KamiSama) is a super user:
  sees, edits, adds and deletes everything, but is **not** a student, teacher or stage manager, never counts for
  classes and never appears in lists.
- KamiSama must still be able to **demo every part of the app** to the client (earn points, redeem prizes, sign up
  for a showcase, check in, mark attendance...) **without changing anything in the real database.**
- The demo person can be given **enough points, or none at all**, depending on what is being shown.
- Answers so far: demo data = **a copy of the real school**; KamiSama steps into roles with **"View as" a person**;
  **only KamiSama can turn demo mode on**; the copy resets **when demo mode is turned off** and with a **"Reset demo" button**.

## 2. How it works

### 2.1 Demo switch (KamiSama only)
- A "DEMO MODE" switch in KamiSama's header. Nobody else ever sees it; the server refuses it for anyone else.
- Turning it on copies the vessel database (`instances/improvazilla/improvazilla.db`, about 0.6 MB) to a private
  file for that KamiSama session (e.g. `instances/improvazilla/demo/<random id>.db`, never committed).
- While it is on, **every vessel database read and write of that session goes to the copy.** The real file is
  never opened for writing by that session. Real users keep using the real database and see nothing.
- A permanent banner on every page: "DEMO: nothing here is saved. [Reset demo] [View as…] [Demo controls] [Exit demo]".
- **Exit demo** and **Reset demo** delete the copy (Reset makes a fresh one). Copies left behind (closed browser)
  are deleted automatically after 12 hours idle and on server start.

### 2.2 "View as" a person
- Inside demo mode only: pick any student, teacher or stage manager from the copy and the whole app behaves
  exactly as if that person were signed in (their home page, their classes, their points, ND mode, language).
- "Back to KamiSama" returns to the super-user view. Still in the same copy.
- Outside demo mode "View as" does not exist (it would let KamiSama act as a real person on real data).

### 2.3 Demo controls (the "points or none" part)
A small panel, demo mode only, acting on the person being viewed (all in the copy):
- **Points:** set to a number (e.g. 0, 15, 200) to show "not enough" vs. "can redeem".
- **Attendance:** add or remove attended sessions for a class, to make the person eligible or not for a showcase
  or a trophy (streaks, Perfect Attendance).
- **Prize Draw:** clear this week's draw, so the draw can be shown again.
- **Demo clock:** pretend it is a given time today (e.g. "15 min before Wednesday class") so self check-in,
  the staff code card and other time windows can be shown at any hour. Affects the demo session only.
- **Scenario presets** (one click, built on the controls above): "Brand-new student", "Regular close to a showcase",
  "Showcase-eligible student with 200 points", "Teacher before class".

### 2.4 Nothing leaves the copy
Every place that can change something outside the vessel database has to be handled while demo mode is on:

| Side effect | In demo mode |
|---|---|
| Emails (welcome, password, showcase, prize, messages) | Not sent. Shown in a "Demo outbox" on screen instead. |
| Platform database (`kotodama.db`: persons, identities, passwords, profile name, new accounts, role links) | Writes blocked or kept in the session only. Found so far: `routes/roster.py` (~642, ~708), `routes_old.py` (~2804, ~2875); full audit is step D1. |
| File uploads (avatars, assets; `supabase_storage.py`) | Kept in the demo folder, deleted with the copy, or refused with a "demo" message. |
| Meetup (aliases, sync), any outside API | Not called. |
| Activity log | Goes to the copy (so it can be shown), never to the real log. |
| Backups (`backup_cron.py`) | Skip demo copies. |
| Real users' sessions | Untouched; demo state lives only in KamiSama's session. |

### 2.5 KamiSama outside demo mode (real database)
- Sees and can edit everything (owner powers), but: not enrolled in any class, not a teacher of any class,
  not on rosters, attendance sheets, showcase counts, trophies, leaderboards or any people list.
- This **undoes the 2026-11-27 setup**: `db/owner_clients.ensure_demo_member` (auto-enrols KamiSama in every
  class) is switched off, and `vessel_engine/teaching.py` stops making it teacher of every class (demos use
  "View as" a real teacher instead).
- **Real-data cleanup needs Alex's explicit yes:** KamiSama's existing enrolments, attendance, points and showcase
  sign-ups in the real database. Step K2 first lists every row (local and production) for approval; nothing is
  deleted before that.

## 3. Demo script (what to show the client)

Each scene: who you view as, the preset or controls to use, what to point out.

| # | Scene | View as | Setup | Shows |
|---|---|---|---|---|
| 1 | The school at a glance | KamiSama (stage manager screens) | none | Dashboard, this week, attendance code card, Performers, Classes & Cohorts |
| 2 | A new student's first day | a student | "Brand-new student", demo clock 15 min before class | Profile, check in with the class word, first point, first trophy (Curtain Up), Front Row |
| 3 | Teacher runs a class | the class's teacher | demo clock at class start | Ensemble Room, attendance code full screen, roll call, class notes, live challenge |
| 4 | Points and prizes | a student | Points 0, then 200 | "Not enough points", then redeem a prize; Prize Draw (clear the week to repeat) |
| 5 | Showcase journey | a student | "Regular close to a showcase", then add one session | Not yet eligible → eligible → sign up → stage manager sees the sign-up |
| 6 | Trophies | a student | Attendance streak | Open vs. exclusive trophies, Recent winners |
| 7 | Messages and callboard | teacher, then student | none | Message a class, student inbox, Demo outbox shows the email that would be sent |
| 8 | Stage manager tools | KamiSama | none | Promotions, Finances, Reports, Activity log (shows the demo's own actions) |
| 9 | Accessibility and Japanese | any | none | ND mode on/off, Japanese, on a phone |
| 10 | Reset | KamiSama | Reset demo | Everything is back; real data never changed |

## 4. Build steps (each one small, tested, committed on its own)

Demo engine (generic, in `vessel_engine/`, so other vessels can use it later):
- [ ] D1 Audit: list every write outside the vessel database reachable from vessel routes (platform DB, email,
      uploads, Meetup, logs). Output: a checked list in this file. No code change.
- [ ] D2 Demo session + database switch: `get_tenant_db` returns the session's copy when demo mode is on; copy
      create / reset / delete / 12 h cleanup. Tests: writes land in the copy, the real file's checksum is unchanged.
- [ ] D3 Guards for every item from D1 (outbox for email, block platform writes, uploads, Meetup off, backups skip).
      Tests per guard.
- [ ] D4 "View as": identity swap inside demo mode only; refused outside it and for anyone but KamiSama.
- [ ] D5 Demo controls: points, attendance, prize draw, demo clock (one clock helper read by self check-in,
      showcases, trophies, prize draw), presets.
- [ ] D6 Banner, switch, outbox and controls UI (ImprovazApp tokens, EN + JA, ND mode, 390 px).

KamiSama as super user:
- [ ] K1 Stop auto-enrolment and "teacher of every class"; exclude KamiSama from every list and count. Tests.
- [ ] K2 List KamiSama's existing rows in the real databases (local, production) → Alex approves → remove.

Finish:
- [ ] F1 Walk through the whole demo script locally (Claude on its own port, then Alex on 5004).
- [ ] F2 Release with the next production release; run K2 in production after a backup.

## 5. Open questions for Alex

1. **Real names in front of the client:** the copy shows real students. Fine for Studio Gokko itself. If this demo
   is ever shown to a *different* school, should names be masked automatically?
2. **"Prices" = prizes?** Assumed: redeeming points for prizes and the Prize Draw. Is there also something about
   class prices / fees to demo?
3. **Production:** demo copies live on the Render disk for the length of a demo (about 0.6 MB each). OK?
4. **Order:** build the demo first (D1–D6), then K1–K2? Until K1, KamiSama stays enrolled as today, so demos keep working.
