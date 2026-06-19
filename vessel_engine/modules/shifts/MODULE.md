# Shifts Module

## Overview

Volunteer shift management system. Tracks shift assignments, student claims, 
point awards (±20 pts), and shift response status (accepted/declined).

**Module ID**: `shifts`

## Runes Configuration

Enable this module on a vessel:

```bash
python scripts/enable_module.py <vessel_slug> shifts
```

Rune flags written during enable:

```json
{
  "features": {
    "shifts": true
  }
}
```

## Database Schema

Creates one main table during `run_migrations()`:

- **`{prefix}_volunteer_shifts`** — Shift records (show_id, role, date, time, student_id, status)
- Additive migrations: `status` column, `bar_slots` tracking

## API Routes

All routes gated with `@require_feature('shifts')`.

| Method | Path | Handler | Auth | Notes |
|--------|------|---------|------|-------|
| POST | `/api/shift/admin-assign` | `api_shift_admin_assign()` | staff (email notify) | assign/clear shift |
| POST | `/api/shift/claim` | `api_shift_claim()` | stage manager (+20 pts) | claim open shift |
| POST | `/api/shift/drop` | `api_shift_drop()` | stage manager (-20 pts) | drop/unassign shift |
| POST | `/api/shift/respond` | `api_shift_respond()` | student (+20 pts if accept) | accept/decline request |
| GET | `/api/shift/my-shifts` | `api_shift_my_shifts()` | student | requested + accepted |

## DB Functions

**Schema & initialization:**
- `_ensure_shift_status_col(tenant)` — Add status column if absent
- `_ensure_bar_slots(tenant)` — Bootstrap bar slot tracking

**Assignment & response:**
- `get_shifts(tenant)` → list[dict] (all shifts)
- `assign_shift(tenant, shift_id, student_id)` → bool (assign or clear if student_id=None)
- `respond_shift(tenant, shift_id, student_id, status)` → bool (accepted|declined)
- `get_student_shifts(tenant, student_id)` → list[dict] (student's requested + accepted)

## Points System

- **Claim shift**: +20 points to student
- **Drop shift**: -20 points from student (min 0)
- **Accept requested shift**: +20 points to student
- **Decline requested shift**: no point change

Points updates hit `{prefix}_clients.points` directly and trigger `update_client_extended()` 
for cached point balance refresh.

## Email Notifications

When staff assigns a shift to a student via `/api/shift/admin-assign`, an email is dispatched:
- Uses `shared_backend.services.email_service.send_shift_assignment_email()`
- Includes shift details (date, time, role), profile link, tenant branding
- Silent fail (logged as warning, does not block assignment)

## Testing

Run module tests:

```bash
pytest vessel_engine/modules/shifts/tests/ -v
```

Test patterns:
- `tests/test_db.py` — Assignment flows, points updates, schema bootstrap
- `tests/test_routes.py` — HTTP endpoints, role-based access (_can_switch_view), @require_feature
