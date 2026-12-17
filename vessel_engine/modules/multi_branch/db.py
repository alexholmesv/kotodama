"""vessel_engine/modules/multi_branch/db.py — branches (dojos inside one vessel): schema and CRUD.

Tables (prefix `{p}` = the vessel's validated prefix, see vessel_engine.db._helpers._p):
  {p}_branches        one row per branch (name, unique slug, federation, city, logo, watermark)
  {p}_branch_members  client <-> branch, many-to-many (who trains where)
  {p}_branch_staff    client <-> branch for managers (which branches they may run)
Members and staff are both `{p}_clients` rows (every person, staff included, has one), so
all keys stay inside the vessel database. Branches are deactivated, never deleted, so
history that points at them stays readable. Membership helpers: membership.py.
"""
import uuid

from database import fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _ensure_soft_delete_cols, _p
from vessel_engine.modules.multi_branch import validation as v

EDITABLE_FIELDS = ("name", "federation", "city", "watermark", "logo_path")
_CLEANERS = {"name": v.clean_name, "federation": v.clean_federation, "city": v.clean_city,
             "watermark": v.clean_watermark, "logo_path": v.clean_logo_path}


# ── Schema ───────────────────────────────────────────────────────────────────
def ensure_schema(tenant: dict) -> None:
    """Additive, idempotent: branches, branch members and branch staff. Safe on every call."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_branches (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
        federation TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '',
        logo_path TEXT NOT NULL DEFAULT '', watermark TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP)""")
    for table in ("branch_members", "branch_staff"):
        db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_{table} (
            branch_id TEXT NOT NULL REFERENCES {p}_branches(id),
            client_id TEXT NOT NULL REFERENCES {p}_clients(id),
            added_by TEXT, added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (branch_id, client_id))""")
        db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_{table}_client ON {p}_{table} (client_id)")
    _ensure_soft_delete_cols(db, f"{p}_clients")   # membership reads filter on deleted_at
    db.commit()


# ── Branches ─────────────────────────────────────────────────────────────────
def get_branch(tenant: dict, branch_id: str) -> dict:
    """One branch with its member count. Unknown id -> BranchNotFoundError."""
    ensure_schema(tenant)
    p = _p(tenant)
    row = fetch_one(
        f"SELECT b.*, (SELECT COUNT(*) FROM {p}_branch_members m WHERE m.branch_id = b.id) "
        f"AS member_count FROM {p}_branches b WHERE b.id = ?", (branch_id,), db=_db(tenant))
    if row is None:
        raise v.BranchNotFoundError("Dojo not found.")
    return row


def get_branch_by_slug(tenant: dict, slug: str) -> dict:
    """One branch by its slug. Unknown slug -> BranchNotFoundError."""
    ensure_schema(tenant)
    row = fetch_one(f"SELECT id FROM {_p(tenant)}_branches WHERE slug = ?", (slug,), db=_db(tenant))
    if row is None:
        raise v.BranchNotFoundError("Dojo not found.")
    return get_branch(tenant, row["id"])


def list_branches(tenant: dict, active_only: bool = False) -> list[dict]:
    """Branches by name, each with `member_count`."""
    ensure_schema(tenant)
    p = _p(tenant)
    where = "WHERE b.active = 1" if active_only else ""
    return fetch_all(
        f"SELECT b.*, (SELECT COUNT(*) FROM {p}_branch_members m WHERE m.branch_id = b.id) "
        f"AS member_count FROM {p}_branches b {where} ORDER BY b.name COLLATE NOCASE", db=_db(tenant))


def _slug_taken(tenant: dict, slug: str, except_id: str = None) -> bool:
    row = fetch_one(f"SELECT id FROM {_p(tenant)}_branches WHERE slug = ? AND id != ?",
                    (slug, except_id or ""), db=_db(tenant))
    return row is not None


def create_branch(tenant: dict, name, slug=None, federation="", city="",
                  watermark="", logo_path="") -> dict:
    """Validate and store a new (active) branch.

    Raises:
        BranchError: invalid input, or the slug is already used by another branch.
    """
    ensure_schema(tenant)
    clean = {field: _CLEANERS[field](raw) for field, raw in
             (("name", name), ("federation", federation), ("city", city),
              ("watermark", watermark), ("logo_path", logo_path))}
    clean_slug = v.clean_slug(slug, clean["name"])
    if _slug_taken(tenant, clean_slug):
        raise v.BranchError("Another dojo already uses that web name.")
    branch_id = str(uuid.uuid4())
    db = _db(tenant)
    db.execute(
        f"INSERT INTO {_p(tenant)}_branches (id, name, slug, federation, city, watermark, logo_path) "
        f"VALUES (?, ?, ?, ?, ?, ?, ?)",
        (branch_id, clean["name"], clean_slug, clean["federation"], clean["city"],
         clean["watermark"], clean["logo_path"]))
    db.commit()
    return get_branch(tenant, branch_id)


def update_branch(tenant: dict, branch_id: str, **fields) -> dict:
    """Change editable fields (and optionally `slug`). Unknown keys raise BranchError.

    Raises:
        BranchNotFoundError: unknown branch.
        BranchError: invalid value, unknown field, or slug used by another branch.
    """
    current = get_branch(tenant, branch_id)
    unknown = set(fields) - set(EDITABLE_FIELDS) - {"slug"}
    if unknown:
        raise v.BranchError(f"Cannot change: {', '.join(sorted(unknown))}.")
    clean = {key: _CLEANERS[key](raw) for key, raw in fields.items() if key != "slug"}
    if "slug" in fields:
        clean["slug"] = v.clean_slug(fields["slug"], clean.get("name", current["name"]))
        if _slug_taken(tenant, clean["slug"], except_id=branch_id):
            raise v.BranchError("Another dojo already uses that web name.")
    if clean:
        assignments = ", ".join(f"{key} = ?" for key in clean)   # keys from the allow-list above
        db = _db(tenant)
        db.execute(f"UPDATE {_p(tenant)}_branches SET {assignments}, updated_at = CURRENT_TIMESTAMP "
                   f"WHERE id = ?", (*clean.values(), branch_id))
        db.commit()
    return get_branch(tenant, branch_id)


def set_branch_active(tenant: dict, branch_id: str, active: bool) -> dict:
    """Activate or deactivate a branch (never deleted). Unknown id -> BranchNotFoundError."""
    get_branch(tenant, branch_id)
    db = _db(tenant)
    db.execute(f"UPDATE {_p(tenant)}_branches SET active = ?, updated_at = CURRENT_TIMESTAMP "
               f"WHERE id = ?", (1 if active else 0, branch_id))
    db.commit()
    return get_branch(tenant, branch_id)
