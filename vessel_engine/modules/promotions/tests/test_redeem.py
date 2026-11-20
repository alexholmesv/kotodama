"""The random prize draw: pool, spending, limits, stock, atomic failure paths."""
import random
import uuid

import pytest

from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions import redeem as rd


def _set_points(tenant, client_id, points):
    from vessel_engine.db import _db, _p
    _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = ? WHERE id = ?", (points, client_id))
    _db(tenant).commit()


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    from vessel_engine.db import create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        yield tenant, create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@test.local")


def test_pool_splits_affordable_from_locked(world):
    tenant, cid = world
    cheap = pdb.create_promotion(tenant, "Sticker", "STICKER", 10)
    dear = pdb.create_promotion(tenant, "Friend free", "FRIEND", 50)
    hidden = pdb.create_promotion(tenant, "Hidden", "X", 5)
    pdb.set_active(tenant, hidden["id"], False)
    _set_points(tenant, cid, 20)
    pool = rd.prize_pool(tenant, cid)
    assert pool["balance"] == 20
    assert [p["id"] for p in pool["eligible"]] == [cheap["id"]]
    assert [(p["id"], p["points_needed"]) for p in pool["locked"]] == [(dear["id"], 30)]


def test_draw_spends_points_and_records_snapshot(world):
    tenant, cid = world
    prize = pdb.create_promotion(tenant, "Ticket discount", "10% OFF", 30, icon="percent")
    _set_points(tenant, cid, 100)
    result = rd.redeem_random(tenant, cid)
    assert (result["promotion"]["id"], result["spent"], result["balance"]) == (prize["id"], 30, 70)
    rows = pdb.list_redemptions(tenant)
    assert [(r["title"], r["badge"], r["icon"], r["cost"], r["client_id"]) for r in rows] == \
        [("Ticket discount", "10% OFF", "percent", 30, cid)]
    assert pdb.lifetime_points(tenant, cid) == 100


def test_draw_only_picks_from_affordable_prizes(world):
    tenant, cid = world
    pdb.create_promotion(tenant, "Sticker", "STICKER", 10, limit_type="repeat")
    pdb.create_promotion(tenant, "Friend free", "FRIEND", 500, limit_type="repeat")
    _set_points(tenant, cid, 100)
    for _ in range(5):
        assert rd.redeem_random(tenant, cid)["promotion"]["title"] == "Sticker"


def test_draw_is_random_across_eligible_prizes(world):
    tenant, cid = world
    for name in ("A", "B", "C"):
        pdb.create_promotion(tenant, name, name, 1, limit_type="repeat")
    _set_points(tenant, cid, 1000)
    seen = {rd.redeem_random(tenant, cid, random.Random(seed))["promotion"]["title"] for seed in range(30)}
    assert seen == {"A", "B", "C"}


def test_not_enough_points_changes_nothing(world):
    tenant, cid = world
    pdb.create_promotion(tenant, "Friend free", "FRIEND", 50)
    _set_points(tenant, cid, 49)
    with pytest.raises(rd.NotEnoughPointsError):
        rd.redeem_random(tenant, cid)
    assert (rd.prize_pool(tenant, cid)["balance"], pdb.list_redemptions(tenant)) == (49, [])


def test_no_prizes_at_all_is_not_enough_points(world):
    tenant, cid = world
    _set_points(tenant, cid, 999)
    with pytest.raises(rd.NotEnoughPointsError):
        rd.redeem_random(tenant, cid)


def test_once_per_student_prize_leaves_the_pool_after_a_win(world):
    tenant, cid = world
    pdb.create_promotion(tenant, "One-timer", "ONCE", 10, limit_type="once")
    _set_points(tenant, cid, 100)
    rd.redeem_random(tenant, cid)
    assert rd.prize_pool(tenant, cid)["eligible"] == []
    with pytest.raises(rd.NothingToWinError):
        rd.redeem_random(tenant, cid)
    assert rd.prize_pool(tenant, cid)["balance"] == 90


def test_repeatable_prize_can_be_won_again(world):
    tenant, cid = world
    pdb.create_promotion(tenant, "Sticker", "STICKER", 10, limit_type="repeat")
    _set_points(tenant, cid, 25)
    rd.redeem_random(tenant, cid)
    rd.redeem_random(tenant, cid)
    with pytest.raises(rd.NotEnoughPointsError):
        rd.redeem_random(tenant, cid)
    assert rd.prize_pool(tenant, cid)["balance"] == 5


def test_stock_cap_sells_out_across_students(world):
    from vessel_engine.db import create_client
    tenant, cid = world
    other = create_client(tenant, full_name="Ken Ito", email=f"{uuid.uuid4().hex[:8]}@test.local")
    pdb.create_promotion(tenant, "Last seat", "LAST", 10, stock=1)
    _set_points(tenant, cid, 50)
    _set_points(tenant, other, 50)
    rd.redeem_random(tenant, cid)
    with pytest.raises(rd.NothingToWinError):
        rd.redeem_random(tenant, other)
    assert rd.prize_pool(tenant, other)["balance"] == 50


def test_claim_failure_rolls_back_points(world):
    tenant, cid = world
    prize = pdb.create_promotion(tenant, "Last seat", "LAST", 10, stock=1)
    _set_points(tenant, cid, 50)
    rd.redeem_random(tenant, cid)
    _set_points(tenant, cid, 50)
    stale = {**prize, "stock": None, "redeemed_count": 0}  # a pool snapshot taken before someone else won
    assert rd._try_claim(tenant, stale, cid) is False
    assert rd.prize_pool(tenant, cid)["balance"] == 50


def test_unknown_student(world):
    tenant, _ = world
    with pytest.raises(rd.UnknownStudentError):
        rd.redeem_random(tenant, "nobody")
    with pytest.raises(rd.UnknownStudentError):
        rd.prize_pool(tenant, "nobody")
