# Class Tracker Module

## Overview

Teacher session notes (went well / went wrong / activities), per-student
notes, and a student self-evaluation questionnaire delivered after each
attended session. Built for BigYes; see `areas/class-tracker-feature.md`
in project memory for the full design doc this implements.

**Module ID**: `class_tracker`

## Runes Configuration

Enable this module on a vessel:

```bash
python scripts/enable_module.py <vessel_slug> class_tracker
```

Rune flags written during enable:

```json
{
  "features": {
    "class_tracker": true
  }
}
```

No module-specific config beyond the feature flag — `DEFAULT_CONFIG` is empty.

## Database Schema

Creates four tables during `run_migrations()` (all additive `CREATE TABLE
IF NOT EXISTS`, idempotent, re-run on every call to any public DB function
— same convention as `challenges`/`trophies`):

- **`{prefix}_class_sessions`** — one row per (class_id, session_date), lazily
  found-or-created the first time anything touches that date. `status`
  ('scheduled'|'cancelled'), `substitute_teacher_id` and `room` support
  future use; nothing currently sets them except the defaults.
- **`{prefix}_session_notes`** — one editable reflection per session (went
  well / went wrong / activities), `visibility` ('private'|'shared').
- **`{prefix}_student_notes`** — an append-only log of dated notes about one
  student per session, each with its own `visibility`.
- **`{prefix}_self_eval_responses`** — one row per (session_id, student_id),
  upserted; `answers` is a JSON blob keyed by question id.

## Student key

`student_id` throughout is `{prefix}_clients.id` (client_id), matching the
attendance/classes precedent — **not** `student_email` (which `challenges`
uses). This was an explicit, confirmed decision (see design doc) given the
two conventions coexist in the codebase.

## Visibility model

Each note (session note or student note) carries its own `visibility`:
'private' (staff-only — never shown to the student the note is about) or
'shared' (visible to the student, via `/api/class-tracker/student-notes/<id>`,
when they view their own notes). This is the conservative reading of "note
visibility is configurable per note" — not explicitly re-confirmed with
Alex, flagged in the design doc as an assumption.

## API Routes

All routes gated with `@require_feature('class_tracker')`. Teacher-facing
routes are further scoped server-side: a plain `teacher` identity can only
act on classes where they are the instructor (stage_manager/owner are
unrestricted) — same pattern as `schedule.py`'s `attendance()` route.

| Method | Path | Handler | Auth |
|--------|------|---------|------|
| GET | `/api/class-tracker/session` | `api_class_tracker_session()` | staff, own class |
| POST | `/api/class-tracker/session-note` | `api_class_tracker_session_note()` | staff, own class |
| POST | `/api/class-tracker/student-note` | `api_class_tracker_student_note()` | staff, own class |
| GET | `/api/class-tracker/student-notes/<student_id>` | `api_class_tracker_student_notes()` | staff (all), or that student (shared-only) |
| GET | `/api/class-tracker/self-eval/questions` | `api_class_tracker_self_eval_questions()` | any authenticated user |
| GET | `/api/class-tracker/self-eval/pending` | `api_class_tracker_self_eval_pending()` | self (current student) |
| POST | `/api/class-tracker/self-eval` | `api_class_tracker_self_eval_submit()` | self (current student) |

## DB Functions

**Schema & initialization:**
- `_ensure_class_tracker_schema(tenant)` — create tables, additive

**Sessions:**
- `get_or_create_session(tenant, class_id, session_date=None)` → dict
- `get_session(tenant, session_id)` → dict | None

**Session notes:**
- `get_session_note(tenant, session_id)` → dict | None
- `upsert_session_note(tenant, session_id, teacher_id, teacher_name, went_well, went_wrong, activities, visibility)` → note_id

**Student notes:**
- `add_student_note(tenant, session_id, student_id, teacher_id, teacher_name, note_text, visibility)` → note_id
- `get_student_notes(tenant, student_id, viewer_role='teacher', limit=50)` → list[dict]

**Self-evaluations:**
- `submit_self_eval(tenant, session_id, student_id, answers)` → eval_id (upsert)
- `get_pending_self_evals(tenant, student_id, lookback_days=14)` → list[dict] — computed live from attendance rows with no matching response yet, same pattern as challenges' live-computed pending list (no new notification plumbing)
- `SELF_EVAL_QUESTIONS` — module-level constant, the 7 fixed questions

## Testing

```bash
pytest vessel_engine/modules/class_tracker/tests/ -v
```

Placeholder tests only — replace with real fixtures.
