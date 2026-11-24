"""vessel_engine/modules/promotions/redeem.py — the random prize draw.

A student never picks a prize: `redeem_random` draws one uniformly from the active promotions
they can afford and are still allowed to win (per-student limit, remaining stock), spends that
promotion's points and records a snapshot of it. Points, redemption row and stock/limit checks
happen in one transaction, so two quick taps cannot overspend or exceed stock.
"""
import random
import uuid
from datetime import datetime, timedelta

from vessel_engine.db._helpers import _db, _p
from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions.config import DRAW_COOLDOWN_DAYS, LIMIT_ONCE, TEST_EMAIL_DOMAINS
from vessel_engine.test_accounts import is_configured_test_email


class RedeemError(Exception):
    """Base for a draw that did not happen. `code` is stable for the UI."""
    code = "redeem_error"


class NotEnoughPointsError(RedeemError):
    code = "not_enough_points"


class NothingToWinError(RedeemError):
    """Points are enough for something, but every affordable prize is sold out or already won."""
    code = "nothing_to_win"


class WeeklyLimitError(RedeemError):
    """One draw per student per 7 days. `next_draw_at` is a UTC 'YYYY-MM-DD HH:MM:SS' string."""
    code = "weekly_limit"

    def __init__(self, message: str, next_draw_at: str = ""):
        super().__init__(message)
        self.next_draw_at = next_draw_at


class UnknownStudentError(RedeemError):
    code = "unknown_student"


def _balance(tenant: dict, client_id: str) -> int:
    row = _db(tenant).execute(f"SELECT points FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()
    if row is None:
        raise UnknownStudentError("Student not found.")
    return int(row[0] or 0)


def is_test_account(tenant: dict, client_id: str) -> bool:
    """Test students (email on a reserved test domain, or listed in TEST_ACCOUNT_EMAILS) skip the weekly limit."""
    row = _db(tenant).execute(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()
    email = ((row[0] if row else "") or "").strip().lower()
    return any(email.endswith("@" + domain) for domain in TEST_EMAIL_DOMAINS) or is_configured_test_email(email)


def draw_status(tenant: dict, client_id: str) -> dict:
    """Whether the student may draw now: {"can_draw", "next_draw_at" (UTC string or ''), "exempt"}."""
    pdb.ensure_schema(tenant)
    if is_test_account(tenant, client_id):
        return {"can_draw": True, "next_draw_at": "", "exempt": True}
    row = _db(tenant).execute(
        f"SELECT MAX(created_at) FROM {_p(tenant)}_promotion_redemptions WHERE client_id = ?", (client_id,)).fetchone()
    last = row[0] if row else None
    if not last:
        return {"can_draw": True, "next_draw_at": "", "exempt": False}
    next_at = datetime.strptime(last[:19], "%Y-%m-%d %H:%M:%S") + timedelta(days=DRAW_COOLDOWN_DAYS)
    return {"can_draw": datetime.utcnow() >= next_at, "next_draw_at": next_at.strftime("%Y-%m-%d %H:%M:%S"),
            "exempt": False}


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


def _try_claim(tenant: dict, promotion: dict, client_id: str, exempt: bool = False) -> str | None:
    """Atomically spend the points and record the win (with a fresh ticket code).

    Returns the new redemption id, or None (rolled back) if the prize no longer fits.
    """
    p, db = _p(tenant), _db(tenant)
    redemption_id, code = str(uuid.uuid4()), pdb.new_ticket_code(tenant)
    try:
        spent = db.execute(f"UPDATE {p}_clients SET points = points - ? WHERE id = ? AND COALESCE(points, 0) >= ?",
                           (promotion["cost"], client_id, promotion["cost"]))
        if spent.rowcount != 1:
            db.rollback()
            return None
        won = db.execute(
            f"INSERT INTO {p}_promotion_redemptions (id, promotion_id, client_id, title, badge, icon, cost, code) "
            f"SELECT ?, pr.id, ?, pr.title, pr.badge, pr.icon, pr.cost, ? FROM {p}_promotions pr "
            f"WHERE pr.id = ? AND pr.active = 1 "
            f"AND (pr.stock IS NULL OR (SELECT COUNT(*) FROM {p}_promotion_redemptions r WHERE r.promotion_id = pr.id) < pr.stock) "
            f"AND (pr.limit_type != ? OR NOT EXISTS (SELECT 1 FROM {p}_promotion_redemptions r "
            f"WHERE r.promotion_id = pr.id AND r.client_id = ?)) "
            f"AND (? = 1 OR NOT EXISTS (SELECT 1 FROM {p}_promotion_redemptions w WHERE w.client_id = ? "
            f"AND w.created_at > datetime('now', '-{int(DRAW_COOLDOWN_DAYS)} days')))",
            (redemption_id, client_id, code, promotion["id"], LIMIT_ONCE, client_id, 1 if exempt else 0, client_id))
        if won.rowcount != 1:
            db.rollback()
            return None
        db.commit()
        return redemption_id
    except Exception:
        db.rollback()
        raise


def redeem_random(tenant: dict, client_id: str, rng: random.Random | None = None) -> dict:
    """Draw a random affordable prize for the student and spend its points.

    Args:
        rng: injectable for tests; defaults to a fresh `random.SystemRandom`.

    Returns:
        {"promotion": <promotion dict>, "spent": int, "balance": int (after),
         "ticket": <redemption dict: id, code, title, badge, icon, cost, student_name, created_at, used_at>}

    Raises:
        UnknownStudentError: no such student.
        NotEnoughPointsError: no active prize costs <= balance (and none is merely sold out).
        NothingToWinError: prizes are affordable but all sold out / already won.
        WeeklyLimitError: this student already drew within the last 7 days (test accounts are exempt).
    """
    rng = rng or random.SystemRandom()
    pdb.ensure_schema(tenant)
    status = draw_status(tenant, client_id)
    if not status["can_draw"]:
        raise WeeklyLimitError("One draw per week. The universe is resting.", status["next_draw_at"])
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
        redemption_id = _try_claim(tenant, promotion, client_id, status["exempt"])
        if redemption_id:
            return {"promotion": promotion, "spent": promotion["cost"], "balance": _balance(tenant, client_id),
                    "ticket": pdb.get_redemption(tenant, redemption_id)}
    again = draw_status(tenant, client_id)  # a double tap may have drawn in between
    if not again["can_draw"]:
        raise WeeklyLimitError("One draw per week. The universe is resting.", again["next_draw_at"])
    raise NothingToWinError("The prize table changed under you — try the draw again.")
