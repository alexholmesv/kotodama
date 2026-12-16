# multi_branch module

Several branches inside one vessel. DojoDesk calls a branch a **dojo** (Ranai Karate and
Ranai Jojutsu in one `dojodesk` vessel). Phase 22.1 in `MASTER_PLAN.md`.

## Runes

```json
{ "features": { "multi_branch": true } }
```

Enable on an existing vessel: `python scripts/enable_module.py <slug> multi_branch`
(creates the tables).

## Tables (`{p}` = vessel prefix)

| Table | Columns | Notes |
|---|---|---|
| `{p}_branches` | id, name, slug (unique), federation, city, logo_path, watermark, active, created_at, updated_at | deactivated, never deleted |
| `{p}_branch_members` | branch_id, client_id, added_by, added_at | who trains where (many-to-many) |
| `{p}_branch_staff` | branch_id, client_id, added_by, added_at | which branches a manager runs |

Members and staff are `{p}_clients` rows, so every key stays in the vessel database.
## Who sees and runs what (`access.py`, 22.1.2)

- Owners (`is_owner`) see and run every active branch.
- Staff (`manager`, `stage_manager`, by real identity type, so a role preview keeps it) run the
  branches in `branch_staff` and also see the ones they train in.
- Everyone else sees only the branches they train in.
- Current branch: the person's choice (session key `branch:<vessel slug>`) while still allowed,
  otherwise the first allowed branch by name. One dojo = always that dojo.

## Python

- `db.py`: `ensure_schema`, `create_branch`, `get_branch`, `get_branch_by_slug`,
  `list_branches`, `update_branch`, `set_branch_active`
- `membership.py`: `add_link` / `remove_link` / `branches_of` / `clients_of` with
  `MEMBERS` or `STAFF`
- `access.py`: `visible_branches`, `managed_branches`, `can_see`, `can_manage`, `resolve_current`
- `web.py` (Flask request): `branch_context()` (cached on `g`), `current_branch()`,
  `choose_branch()`, `require_branch_manager(branch_id)` (403), `my_client_id()`
- `validation.py`: `BranchError`, `BranchNotFoundError` and the field cleaners
  (messages are safe to show)

## Routes

- `GET /api/branches/mine`: visible branches, current one, `can_manage_current`
- `POST /branch/switch`: form or JSON `{branch_id, next}`; 403 for a branch the person may not
  see; form posts redirect to `next` (same-site paths only, else `/dashboard`)

Templates get `branch_context` = `{branches, current, can_manage_current, show_switcher}` on every
page while the feature is on (`renderer.py`). Owner screen: 22.1.3.

## Tests

```bash
pytest vessel_engine/modules/multi_branch/tests/ -v
```
