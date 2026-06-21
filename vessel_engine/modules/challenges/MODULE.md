# Challenges Module

## Overview

Challenge posting, accepting, response submission, peer rating, and winner resolution system. 
Part of the BigYes theatrical improv platform.

**Module ID**: `challenges`

## Runes Configuration

Enable this module on a vessel:

```bash
python scripts/enable_module.py <vessel_slug> challenges
```

Rune flags written during enable:

```json
{
  "features": {
    "challenges": true
  },
  "challenges_default_points": 20,
  "challenges_default_duration_hours": 48,
  "challenges_response_window_seconds": 30
}
```

## Database Schema

Creates four tables during `run_migrations()`:

- **`{prefix}_challenges`** — Challenge definitions (title, description, poster, expiry, winner)
- **`{prefix}_challenge_acceptances`** — Challenge acceptance records (student, accepted_at, response_due)
- **`{prefix}_challenge_responses`** — Submitted responses (student, response_text, created_at)
- **`{prefix}_challenge_ratings`** — Peer ratings (rater, response, is_favorite)

## API Routes

All routes gated with `@require_feature('challenges')`.

| Method | Path | Handler | Auth |
|--------|------|---------|------|
| GET | `/api/challenge/pending` | `api_challenge_pending()` | `@require_vessel_auth` |
| POST | `/api/challenge/post` | `api_challenge_post()` | teacher/SM |
| POST | `/api/challenge/accept` | `api_challenge_accept()` | student |
| POST | `/api/challenge/submit` | `api_challenge_submit()` | student (30s window) |
| GET | `/api/challenge/responses/<id>` | `api_challenge_get_responses()` | student |
| POST | `/api/challenge/rate` | `api_challenge_rate()` | student |
| POST | `/api/challenge/resolve/<id>` | `api_challenge_resolve()` | teacher/SM (≥48h) |
| GET | `/api/challenge/debug` | `api_challenge_debug()` | SM (diagnostic) |
| POST | `/api/challenge/deploy` | `api_challenge_deploy()` | teacher/SM |
| POST | `/api/challenge/close/<id>` | `api_challenge_close()` | teacher/SM |
| POST | `/api/challenge/delete/<id>` | `api_challenge_delete()` | teacher/SM |

## DB Functions

**Schema & initialization:**
- `_ensure_challenge_schema(tenant)` — Create tables, run additive migrations

**CRUD & lifecycle:**
- `get_pending_challenges(tenant, student_email, class_id)` — Filter by student and/or class
- `get_all_challenges(tenant, limit=50)` — Recent challenges (resolved + unresolved)
- `post_challenge(tenant, title, description, posted_by, posted_by_name, points, class_id)` → challenge_id
- `accept_challenge(tenant, challenge_id, student_email, student_name)` → bool
- `submit_challenge_response(tenant, challenge_id, student_email, student_name, response_text)` → bool
- `get_challenge_responses(tenant, challenge_id)` → list[dict]
- `rate_challenge_response(tenant, challenge_id, rater_email, response_id, is_favorite)` → bool
- `resolve_challenge_winner(tenant, challenge_id)` → dict | None (winner info)
- `close_challenge(tenant, challenge_id)` → bool
- `delete_challenge(tenant, challenge_id)` → bool

## Testing

Run module tests:

```bash
pytest vessel_engine/modules/challenges/tests/ -v
```

Test patterns:
- `tests/test_db.py` — DB function contracts, schema bootstrap
- `tests/test_routes.py` — HTTP endpoint responses, auth gates, @require_feature
