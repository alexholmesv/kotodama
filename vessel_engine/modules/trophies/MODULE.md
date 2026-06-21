# Trophies Module

## Overview

Achievement and trophy system. Tracks student accomplishments and awards visual 
recognition when award criteria are met (e.g., perfect attendance, challenge wins).

**Module ID**: `trophies`

## Runes Configuration

Enable this module on a vessel:

```bash
python scripts/enable_module.py <vessel_slug> trophies
```

Rune flags written during enable:

```json
{
  "features": {
    "trophies": true
  }
}
```

## Database Schema

Creates two tables during `run_migrations()`:

- **`{prefix}_trophies`** — Trophy definitions (name, description, icon_url, award_criteria)
- **`{prefix}_student_trophies`** — Student awards (student_email, trophy_id, awarded_at)

## API Routes

All routes gated with `@require_feature('trophies')`.

| Method | Path | Handler | Auth |
|--------|------|---------|------|
| GET | `/api/trophies` | `api_trophies()` | student (auto-evaluates + awards) |
| GET | `/api/trophies/all` | `api_trophies_all()` | student (all definitions + stats) |

## DB Functions

**Schema & initialization:**
- `_ensure_trophy_schema(tenant)` — Create tables, run additive migrations

**Award criteria checks:**
- `_check_perfect_attendance(tenant, client_email)` → bool
- `_check_and_award_trophies(tenant, client_email)` → list[dict] (newly awarded)

**Query functions:**
- `get_student_trophies(tenant, client_email)` → list[dict] (earned by student)
- `get_all_trophies(tenant)` → list[dict] (all definitions + earned counts)

## Trigger Points

Trophy awards are evaluated (and awarded if criteria met) at:
- POST `/api/challenge/submit` — After challenge response submission
- POST `/api/challenge/resolve/<id>` — When challenge winner is resolved

To manually trigger award evaluation for a student:

```python
from vessel_engine.db.bigyes.trophies import _check_and_award_trophies
newly_awarded = _check_and_award_trophies(tenant, student_email)
```

## Testing

Run module tests:

```bash
pytest vessel_engine/modules/trophies/tests/ -v
```

Test patterns:
- `tests/test_db.py` — Award criteria checks, schema bootstrap
- `tests/test_routes.py` — HTTP endpoint responses, @require_feature, eager award evaluation
