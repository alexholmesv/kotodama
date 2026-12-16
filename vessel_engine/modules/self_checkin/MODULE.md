# self_checkin

Students check themselves in to class with an improv word the teacher shows (4 digits until 2026-12-16). Phase 18.7 (ImprovazApp). Gated feature id: `self_checkin`. Enable per vessel: `python scripts/enable_module.py improvazilla self_checkin` (production too; stored in the DB, a push does not do it).

## Rules
- Any registered student with a student record. The class must be running (not deleted or stopped) and have a real session today (`is_real_session`).
- Walk-ins (19.10): a student who is not enrolled can check in with the code. It counts for that session only (no enrolment), counts toward that class's showcase, and never wins Front Row.
- Window: 15 min before the class start to 15 min after its end. ASSUMPTIONS in `config.py`: classes store only a start time, so every class is 2 hours (`CLASS_MINUTES`) and the timezone is `Asia/Tokyo` (the vessel clock uses the same unless the Runes set `timezone`).
- One code per class per day, made on first ask (`get_or_create_code`), stable all day. The code is a random word from `words.py`, never handed out (to any class) within `NO_REPEAT_DAYS` = 182 days of its last use; if all were used that recently, the least recently used comes back. Matching ignores case, spaces and punctuation (`normalize`). Codes made before 2026-12-16 are 4 digits and still work.
- Staff see each code from `STAFF_PREVIEW_MINUTES` = 60 before the start (dashboard card); display only, the per-class endpoint still answers all day.
- Once per student per class day. Refused if a teacher already marked the student absent. 5 wrong codes lock the student out for that class day (ask the teacher).
- Counts exactly like a teacher mark: `set_attendance(..., "present", day)` (+1 point, showcase and trophy hooks). Teachers/owners can always override with the normal attendance controls.
- Front Row (18.8, trophy_scheme exclusive): the first valid self check-in per class day wins it (moment key `class_id:date`, 5 points, winnable every week).

## Tables
`{p}_checkin_codes` (class_id, session_date, code), `{p}_self_checkins` (client_id, class_id, session_date, ip, checked_in_at; UNIQUE per student/class/day), `{p}_checkin_fails` (wrong-code counter).

## API
- `GET /api/my/checkin`: today's classes whose window is open now, the student's own first, the rest flagged `walk_in`. `POST /api/my/checkin {class_id, code}`: refusal codes not_available, no_session_today, too_early, too_late, wrong_code (+tries_left), locked, already_checked_in, marked_absent.
- `GET /api/class/<id>/checkin-code`: teacher of that class / stage manager / owner.
- `GET /api/checkin-codes/today`: staff dashboard list, until check-in closes. Teachers: their classes; stage managers/owners: all, their own first (`mine`, by `vessel_engine/teaching.py`: the demo owner, i.e. ImprovazApp's KamiSama login, teaches every class). Each: state later|staff_only|open, code (null while later), shows_at, opens_at, closes_at.
- `GET /api/attendance-sheet/self?class_id=&date=`: who checked in on their own and when (IP only for stage managers/owners).

## UI (ImprovazApp)
Profile "CHECK IN" card, ND student "Check in to class" task, staff "ATTENDANCE CODE" card (`partials/_class_code_card.html` + `js/checkin-code.js`, refreshes every 30 s) at the top of the stage manager dashboard (also inside the ND action box), Ensemble Room and Attendance page, ND teacher "Show class code" task, "Self check-in" tag on the Attendance page. JA strings: JV28/JV29/JV32/JV33.

## Tests
`python -m pytest vessel_engine/modules/self_checkin`
