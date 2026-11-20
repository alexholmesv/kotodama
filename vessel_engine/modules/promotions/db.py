"""vessel_engine/modules/promotions/db.py — promotions and their redemptions: schema and CRUD.

A promotion is something staff define (a headline badge, an icon, a points cost, limits) and a
student redeems by spending Yes-And points. Each redemption stores a snapshot of the promotion
(title, badge, icon, cost), so history stays readable after a promotion is edited or deleted.

Table prefix `{p}` is the vessel's own validated prefix (see vessel_engine.db._helpers._p);
every value is bound as a parameter.
"""
import secrets
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.promotions import validation as v
from vessel_engine.modules.promotions.config import (DEFAULT_ICON, DEFAULT_LIMIT, TICKET_CODE_ALPHABET,
                                                     TICKET_CODE_LENGTH)

EDITABLE_FIELDS = ("title", "badge", "description", "icon", "cost", "limit_type", "stock")
_CLEANERS = {"title": v.clean_title, "badge": v.clean_badge, "description": v.clean_description,
             "icon": v.clean_icon, "cost": v.clean_cost, "limit_type": v.clean_limit, "stock": v.clean_stock}
DEFAULT_REDEMPTION_LIMIT = 200


# ── Schema ───────────────────────────────────────────────────────────────────
def ensure_schema(tenant: dict) -> None:
    """Additive, idempotent: promotions + redemptions tables. Safe on every call."""
    p, db = _p(tenant), _db(tenant)
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_promotions (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, badge TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', icon TEXT NOT NULL DEFAULT '{DEFAULT_ICON}',
        cost INTEGER NOT NULL, limit_type TEXT NOT NULL DEFAULT '{DEFAULT_LIMIT}',
        stock INTEGER, active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    db.execute(f"""CREATE TABLE IF NOT EXISTS {p}_promotion_redemptions (
        id TEXT PRIMARY KEY, promotion_id TEXT NOT NULL, client_id TEXT NOT NULL,
        title TEXT NOT NULL, badge TEXT NOT NULL, icon TEXT NOT NULL, cost INTEGER NOT NULL,
        code TEXT, used_at TIMESTAMP, used_by TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    have = {row[1] for row in db.execute(f"PRAGMA table_info({p}_promotion_redemptions)").fetchall()}
    for column in ("code TEXT", "used_at TIMESTAMP", "used_by TEXT"):   # tables made before tickets existed
        if column.split()[0] not in have:
            db.execute(f"ALTER TABLE {p}_promotion_redemptions ADD COLUMN {column}")
    db.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{p}_promo_redemptions_code "
               f"ON {p}_promotion_redemptions (code) WHERE code IS NOT NULL")
    db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_promo_redemptions_promo "
               f"ON {p}_promotion_redemptions (promotion_id, client_id)")
    db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_promo_redemptions_client "
               f"ON {p}_promotion_redemptions (client_id)")
    db.commit()


# ── Promotions ───────────────────────────────────────────────────────────────
def get_promotion(tenant: dict, promotion_id: str) -> dict:
    """One promotion with how many times it has been redeemed. Unknown id -> PromotionNotFoundError."""
    ensure_schema(tenant)
    p = _p(tenant)
    row = fetch_one(
        f"SELECT pr.*, (SELECT COUNT(*) FROM {p}_promotion_redemptions r WHERE r.promotion_id = pr.id) "
        f"AS redeemed_count FROM {p}_promotions pr WHERE pr.id = ?", (promotion_id,), db=_db(tenant))
    if row is None:
        raise v.PromotionNotFoundError("Promotion not found.")
    return row


def list_promotions(tenant: dict, active_only: bool = False) -> list[dict]:
    """Promotions, cheapest first (then by title), each with `redeemed_count`."""
    ensure_schema(tenant)
    p = _p(tenant)
    where = "WHERE pr.active = 1" if active_only else ""
    return fetch_all(
        f"SELECT pr.*, (SELECT COUNT(*) FROM {p}_promotion_redemptions r WHERE r.promotion_id = pr.id) "
        f"AS redeemed_count FROM {p}_promotions pr {where} ORDER BY pr.cost, pr.title", db=_db(tenant))


def create_promotion(tenant: dict, title, badge, cost, description="", icon=DEFAULT_ICON,
                     limit_type=DEFAULT_LIMIT, stock=None) -> dict:
    """Validate and store a new (active) promotion.

    Raises:
        PromotionError: any invalid field.
    """
    values = (v.clean_title(title), v.clean_badge(badge), v.clean_description(description),
              v.clean_icon(icon), v.clean_cost(cost), v.clean_limit(limit_type), v.clean_stock(stock))
    ensure_schema(tenant)
    promotion_id = str(uuid.uuid4())
    execute(f"INSERT INTO {_p(tenant)}_promotions (id, title, badge, description, icon, cost, limit_type, stock) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (promotion_id, *values), db=_db(tenant))
    return get_promotion(tenant, promotion_id)


def update_promotion(tenant: dict, promotion_id: str, **fields) -> dict:
    """Change any of EDITABLE_FIELDS (each validated). Unknown field names are rejected.

    Raises:
        PromotionNotFoundError: unknown promotion.
        PromotionError: unknown field, or an invalid value.
    """
    get_promotion(tenant, promotion_id)
    unknown = sorted(set(fields) - set(EDITABLE_FIELDS))
    if unknown:
        raise v.PromotionError(f"Cannot edit: {', '.join(unknown)}.")
    cleaned = {name: _CLEANERS[name](value) for name, value in fields.items()}
    if cleaned:
        assignments = ", ".join(f"{name} = ?" for name in cleaned)  # names come from EDITABLE_FIELDS only
        execute(f"UPDATE {_p(tenant)}_promotions SET {assignments} WHERE id = ?",
                (*cleaned.values(), promotion_id), db=_db(tenant))
    return get_promotion(tenant, promotion_id)


def set_active(tenant: dict, promotion_id: str, active: bool) -> dict:
    """Show or hide a promotion for students. Redemptions already made are untouched."""
    get_promotion(tenant, promotion_id)
    execute(f"UPDATE {_p(tenant)}_promotions SET active = ? WHERE id = ?",
            (1 if active else 0, promotion_id), db=_db(tenant))
    return get_promotion(tenant, promotion_id)


def delete_promotion(tenant: dict, promotion_id: str) -> None:
    """Delete a promotion. Its redemptions stay (they carry their own snapshot)."""
    get_promotion(tenant, promotion_id)
    execute(f"DELETE FROM {_p(tenant)}_promotions WHERE id = ?", (promotion_id,), db=_db(tenant))


# ── Redemptions / tickets ────────────────────────────────────────────────────
_REDEMPTION_SELECT = (
    "SELECT r.id, r.promotion_id, r.title, r.badge, r.icon, r.cost, r.code, r.used_at, r.used_by, "
    "r.created_at, r.client_id, c.full_name AS student_name, c.email AS student_email "
    "FROM {p}_promotion_redemptions r LEFT JOIN {p}_clients c ON c.id = r.client_id ")


def normalize_code(raw) -> str:
    """What a person typed ('kq7-m2p ', 'KQ7 M2P') -> the stored form 'KQ7M2P'."""
    return "".join(ch for ch in str(raw or "").upper() if ch.isalnum())


def format_code(code: str) -> str:
    """Stored 'KQ7M2P' -> shown 'KQ7-M2P'."""
    return f"{code[:3]}-{code[3:]}" if code and len(code) > 3 else (code or "")


def new_ticket_code(tenant: dict) -> str:
    """A fresh random code, unique among this vessel's tickets (the unique index is the backstop)."""
    ensure_schema(tenant)
    p, db = _p(tenant), _db(tenant)
    while True:
        code = "".join(secrets.choice(TICKET_CODE_ALPHABET) for _ in range(TICKET_CODE_LENGTH))
        if db.execute(f"SELECT 1 FROM {p}_promotion_redemptions WHERE code = ?", (code,)).fetchone() is None:
            return code


def get_redemption(tenant: dict, redemption_id: str) -> dict:
    """One ticket with the student's name. Unknown id -> RedemptionNotFoundError."""
    ensure_schema(tenant)
    row = fetch_one(_REDEMPTION_SELECT.format(p=_p(tenant)) + "WHERE r.id = ?", (redemption_id,), db=_db(tenant))
    if row is None:
        raise v.RedemptionNotFoundError("Ticket not found.")
    return row


def get_redemption_by_code(tenant: dict, code) -> dict:
    """Look a ticket up by the code on it (case, spaces and hyphens ignored). Unknown -> RedemptionNotFoundError."""
    ensure_schema(tenant)
    row = fetch_one(_REDEMPTION_SELECT.format(p=_p(tenant)) + "WHERE r.code = ?", (normalize_code(code),), db=_db(tenant))
    if row is None:
        raise v.RedemptionNotFoundError("No ticket has that code.")
    return row


def set_used(tenant: dict, redemption_id: str, used: bool, by: str = "") -> bool:
    """Mark a ticket used (or undo that). Atomic, so two desks cannot both cash the same ticket.

    Returns:
        True if the status changed; False if it already was that way (e.g. already used).

    Raises:
        RedemptionNotFoundError: unknown ticket.
    """
    get_redemption(tenant, redemption_id)
    p, db = _p(tenant), _db(tenant)
    if used:
        changed = db.execute(f"UPDATE {p}_promotion_redemptions SET used_at = CURRENT_TIMESTAMP, used_by = ? "
                             f"WHERE id = ? AND used_at IS NULL", (by or "", redemption_id)).rowcount
    else:
        changed = db.execute(f"UPDATE {p}_promotion_redemptions SET used_at = NULL, used_by = NULL "
                             f"WHERE id = ? AND used_at IS NOT NULL", (redemption_id,)).rowcount
    db.commit()
    return changed == 1


def list_redemptions(tenant: dict, limit: int = DEFAULT_REDEMPTION_LIMIT) -> list[dict]:
    """Newest first, with the student's name/email and ticket code/used status, for the maintainer's list."""
    ensure_schema(tenant)
    return fetch_all(_REDEMPTION_SELECT.format(p=_p(tenant)) + "ORDER BY r.created_at DESC, r.id LIMIT ?",
                     (limit,), db=_db(tenant))


def redemption_count(tenant: dict, promotion_id: str, client_id: str | None = None) -> int:
    """How often a promotion was redeemed, overall or by one student."""
    ensure_schema(tenant)
    sql = f"SELECT COUNT(*) AS n FROM {_p(tenant)}_promotion_redemptions WHERE promotion_id = ?"
    params: tuple = (promotion_id,)
    if client_id:
        sql, params = sql + " AND client_id = ?", (promotion_id, client_id)
    return int(fetch_one(sql, params, db=_db(tenant))["n"])


def total_spent(tenant: dict, client_id: str) -> int:
    """Every point this student has ever spent on promotions."""
    ensure_schema(tenant)
    row = fetch_one(f"SELECT COALESCE(SUM(cost), 0) AS total FROM {_p(tenant)}_promotion_redemptions "
                    f"WHERE client_id = ?", (client_id,), db=_db(tenant))
    return int(row["total"])


def lifetime_points(tenant: dict, client_id: str) -> int:
    """Points earned over time = the current balance + everything spent on promotions."""
    row = fetch_one(f"SELECT COALESCE(points, 0) AS points FROM {_p(tenant)}_clients WHERE id = ?",
                    (client_id,), db=_db(tenant))
    return int((row or {}).get("points", 0)) + total_spent(tenant, client_id)
