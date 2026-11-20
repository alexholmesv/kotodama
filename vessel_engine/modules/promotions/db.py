"""vessel_engine/modules/promotions/db.py — promotions and their redemptions: schema and CRUD.

A promotion is something staff define (a headline badge, an icon, a points cost, limits) and a
student redeems by spending Yes-And points. Each redemption stores a snapshot of the promotion
(title, badge, icon, cost), so history stays readable after a promotion is edited or deleted.

Table prefix `{p}` is the vessel's own validated prefix (see vessel_engine.db._helpers._p);
every value is bound as a parameter.
"""
import uuid

from database import execute, fetch_all, fetch_one
from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.promotions import validation as v
from vessel_engine.modules.promotions.config import DEFAULT_ICON, DEFAULT_LIMIT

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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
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


# ── Redemptions (read) ───────────────────────────────────────────────────────
def list_redemptions(tenant: dict, limit: int = DEFAULT_REDEMPTION_LIMIT) -> list[dict]:
    """Newest first, with the student's name and email, for the maintainer's redemptions list."""
    ensure_schema(tenant)
    p = _p(tenant)
    return fetch_all(
        f"SELECT r.id, r.promotion_id, r.title, r.badge, r.icon, r.cost, r.created_at, r.client_id, "
        f"c.full_name AS student_name, c.email AS student_email "
        f"FROM {p}_promotion_redemptions r LEFT JOIN {p}_clients c ON c.id = r.client_id "
        f"ORDER BY r.created_at DESC, r.id LIMIT ?", (limit,), db=_db(tenant))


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
