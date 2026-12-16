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
Owners run every branch without staff rows (access rule: 22.1.2).

## Python

- `db.py`: `ensure_schema`, `create_branch`, `get_branch`, `get_branch_by_slug`,
  `list_branches`, `update_branch`, `set_branch_active`
- `membership.py`: `add_link` / `remove_link` / `branches_of` / `clients_of` with
  `MEMBERS` or `STAFF`
- `validation.py`: `BranchError`, `BranchNotFoundError` and the field cleaners
  (messages are safe to show)

## Routes

None yet (22.1.2 switcher, 22.1.3 owner screen).

## Tests

```bash
pytest vessel_engine/modules/multi_branch/tests/ -v
```
