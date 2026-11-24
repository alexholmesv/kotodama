# self_checkin

Students check themselves in to class with a 4-digit code the teacher shows. Phase 18.7 (Improvazilla). Gated feature id: `self_checkin`. Enable per vessel: `python scripts/enable_module.py improvazilla self_checkin` (production too; stored in the DB, a push does not do it).

## Rules
- Enrolled students only; the class must have a real session today (`is_real_session`).
- Window: 15 min before the class start to 15 min after its end. ASSUMPTIONS in `config.py`: classes store only a start time, so every class is 2 hours (`CLASS_MINUTES`) and the timezone is `Asia/Tokyo`.
- One 4-digit code per class per day, made on first ask (`get_or_create_code`), stable all day.
- Once per student per class day. Refused if a teacher already marked the student absent. 5 wrong codes lock the student out for that class day (ask the teacher).
- Counts exactly like a teacher mark: `set_attendance(..., "present", day)` (+1 point, showcase and trophy hooks). Teachers/owners can always override with the normal attendance controls.
- Front Row (18.8, trophy_scheme exclusive): the first valid self check-in per class day wins it (moment key `class_id:date`, 5 points, winnable every week).

## Tables
`{p}_checkin_codes` (class_id, session_date, code), `{p}_self_checkins` (client_id, class_id, session_date, ip, checked_in_at; UNIQUE per student/class/day), `{p}_checkin_fails` (wrong-code counter).

## API
- `GET /api/my/checkin`: today's classes whose window is open now. `POST /api/my/checkin {class_id, code}`: refusal codes not_enrolled, no_session_today, too_early, too_late, wrong_code (+tries_left), locked, already_checked_in, marked_absent.
- `GET /api/class/<id>/checkin-code`: teacher of that class / stage manager / owner.
- `GET /api/attendance-sheet/self?class_id=&date=`: who checked in on their own and when (IP only for stage managers/owners).

## UI (Improvazilla)
Profile "CHECK IN" card, ND student "Check in to class" task, Ensemble Room "CLASS CODE" panel, ND teacher "Show class code" task, "Self check-in" tag on the Attendance page. JA strings: JV28/JV29.

## Tests
`python -m pytest vessel_engine/modules/self_checkin` (17 tests)
