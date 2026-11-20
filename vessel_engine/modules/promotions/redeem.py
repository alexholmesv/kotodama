"""vessel_engine/modules/promotions/redeem.py — the random prize draw.

A student never picks a prize: `redeem_random` draws one uniformly from the active promotions
they can afford and are still allowed to win (per-student limit, remaining stock), spends that
promotion's points and records a snapshot of it. Points, redemption row and stock/limit checks
happen in one transaction, so two quick taps cannot overspend or exceed stock.
"""
import random
import uuid

from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions.config import LIMIT_ONCE


class RedeemError(Exception):
    """Base for a draw that did not happen. `code` is stable for the UI."""
    code = "redeem_error"


class NotEnoughPointsError(RedeemError):
    code = "not_enough_points"


class NothingToWinError(RedeemError):
    """Points are enough for something, but every affordable prize is sold out or already won."""
    code = "nothing_to_win"


class UnknownStudentError(RedeemError):
    code = "unknown_student"


def _balance(tenant: dict, client_id: str) -> int:
    row = _db(tenant).execute(f"SELECT points FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()
    if row is None:
        raise UnknownStudentError("Student not found.")
    return int(row[0] or 0)


def _winnable(tenant: dict, promotion: dict, client_id: str) -> bool:
    stock = promotion["stock"]
    if stock is not None and promotion["redeemed_count"] >= stock:
        return False
    return not (promotion["limit_type"] == LIMIT_ONCE and pdb.redemption_count(tenant, promotion["id"], client_id))


def prize_pool(tenant: dict, client_id: str) -> dict:
    """What the Redeem page shows: balance, prizes in the draw, and prizes still out of reach.

    Returns {"balance", "eligible": [...], "locked": [... each with "points_needed"]}.
    Sold-out / already-won prizes appear in neither list.

    Raises:
        UnknownStudentError: no such student.
    """
    balance = _balance(tenant, client_id)
    eligible, locked = [], []
    for promotion in pdb.list_promotions(tenant, active_only=True):
        if not _winnable(tenant, promotion, client_id):
            continue
        if promotion["cost"] <= balance:
            eligible.append(promotion)
        else:
            locked.append({**promotion, "points_needed": promotion["cost"] - balance})
    return {"balance": balance, "eligible": eligible, "locked": locked}


def _try_claim(tenant: dict, promotion: dict, client_id: str) -> bool:
    """Atomically spend the points and record the win; False (and rolled back) if it no longer fits."""
    p, db = _p(tenant), _db(tenant)
    try:
        spent = db.execute(f"UPDATE {p}_clients SET points = points - ? WHERE id = ? AND COALESCE(points, 0) >= ?",
                           (promotion["cost"], client_id, promotion["cost"]))
        if spent.rowcount != 1:
            db.rollback()
            return False
        won = db.execute(
            f"INSERT INTO {p}_promotion_redemptions (id, promotion_id, client_id, title, badge, icon, cost) "
            f"SELECT ?, pr.id, ?, pr.title, pr.badge, pr.icon, pr.cost FROM {p}_promotions pr "
            f"WHERE pr.id = ? AND pr.active = 1 "
            f"AND (pr.stock IS NULL OR (SELECT COUNT(*) FROM {p}_promotion_redemptions r WHERE r.promotion_id = pr.id) < pr.stock) "
            f"AND (pr.limit_type != ? OR NOT EXISTS (SELECT 1 FROM {p}_promotion_redemptions r "
            f"WHERE r.promotion_id = pr.id AND r.client_id = ?))",
            (str(uuid.uuid4()), client_id, promotion["id"], LIMIT_ONCE, client_id))
        if won.rowcount != 1:
            db.rollback()
            return False
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def redeem_random(tenant: dict, client_id: str, rng: random.Random | None = None) -> dict:
    """Draw a random affordable prize for the student and spend its points.

    Args:
        rng: injectable for tests; defaults to a fresh `random.SystemRandom`.

    Returns:
        {"promotion": <promotion dict>, "spent": int, "balance": int (after)}

    Raises:
        UnknownStudentError: no such student.
        NotEnoughPointsError: no active prize costs <= balance (and none is merely sold out).
        NothingToWinError: prizes are affordable but all sold out / already won.
    """
    rng = rng or random.SystemRandom()
    pdb.ensure_schema(tenant)
    pool = prize_pool(tenant, client_id)
    if not pool["eligible"]:
        affordable_but_gone = any(
            pr["cost"] <= pool["balance"] and not _winnable(tenant, pr, client_id)
            for pr in pdb.list_promotions(tenant, active_only=True))
        raise (NothingToWinError("Every prize you can afford is already gone.") if affordable_but_gone
               else NotEnoughPointsError("Not enough Yes-And points for any prize yet."))
    candidates = list(pool["eligible"])
    rng.shuffle(candidates)
    for promotion in candidates:  # a concurrent redemption may have used one up: fall through to the next
        if _try_claim(tenant, promotion, client_id):
            return {"promotion": promotion, "spent": promotion["cost"], "balance": _balance(tenant, client_id)}
    raise NothingToWinError("The prize table changed under you — try the draw again.")
