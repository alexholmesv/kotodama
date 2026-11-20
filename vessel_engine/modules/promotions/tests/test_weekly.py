"""One draw per student per rolling 7 days; test accounts (reserved test domains) are exempt."""
import random
import uuid
from datetime import datetime, timedelta

import pytest

from vessel_engine.modules.promotions import db as pdb
from vessel_engine.modules.promotions import redeem as rd
from vessel_engine.modules.promotions.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, STUDENT, _feature_on, _login, _post, _prize, _remember_owner_password, owner, world)


def _student(tenant, domain):
    from vessel_engine.db import create_client
    return create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@{domain}")


def _points(tenant, client_id, points):
    from vessel_engine.db import _db, _p
    _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = ? WHERE id = ?", (points, client_id))
    _db(tenant).commit()


def _backdate(tenant, days):
    from vessel_engine.db import _db, _p
    when = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    _db(tenant).execute(f"UPDATE {_p(tenant)}_promotion_redemptions SET created_at = ?", (when,))
    _db(tenant).commit()


@pytest.fixture()
def real_students(monkeypatch):
    """Only example.com counts as a test account here; every other domain is a real person."""
    monkeypatch.setattr(rd, "TEST_EMAIL_DOMAINS", ("example.com",))


@pytest.fixture()
def vessel(provisioned_vessel, flask_app):
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        pdb.create_promotion(tenant, "Sticker", "STICKER", 10, limit_type="repeat")
        yield tenant


def test_second_draw_in_the_same_week_is_refused_even_with_points_left(vessel, real_students):
    cid = _student(vessel, "school.org")
    _points(vessel, cid, 100)
    first = rd.redeem_random(vessel, cid, random.Random(1))
    assert first["balance"] == 90
    with pytest.raises(rd.WeeklyLimitError) as refused:
        rd.redeem_random(vessel, cid, random.Random(1))
    assert refused.value.code == "weekly_limit" and refused.value.next_draw_at
    assert rd._balance(vessel, cid) == 90                      # nothing was spent
    status = rd.draw_status(vessel, cid)
    assert status["can_draw"] is False and status["exempt"] is False
    next_at = datetime.strptime(status["next_draw_at"], "%Y-%m-%d %H:%M:%S")
    assert timedelta(days=6, hours=23) < next_at - datetime.utcnow() <= timedelta(days=7)


def test_draw_opens_again_after_seven_days(vessel, real_students):
    cid = _student(vessel, "school.org")
    _points(vessel, cid, 100)
    rd.redeem_random(vessel, cid)
    _backdate(vessel, 6)
    assert rd.draw_status(vessel, cid)["can_draw"] is False
    _backdate(vessel, 8)
    assert rd.draw_status(vessel, cid)["can_draw"] is True
    assert rd.redeem_random(vessel, cid)["balance"] == 80


def test_the_claim_itself_enforces_the_limit(vessel, real_students):
    """Even if two taps both pass the pre-check, the atomic claim lets only one through."""
    cid = _student(vessel, "school.org")
    _points(vessel, cid, 100)
    prize = pdb.list_promotions(vessel)[0]
    assert rd._try_claim(vessel, prize, cid, exempt=False)
    assert rd._try_claim(vessel, prize, cid, exempt=False) is None
    assert rd._balance(vessel, cid) == 90                      # the failed claim's points were rolled back


def test_weeks_are_per_student(vessel, real_students):
    a, b = _student(vessel, "school.org"), _student(vessel, "school.org")
    _points(vessel, a, 100), _points(vessel, b, 100)
    rd.redeem_random(vessel, a)
    assert rd.redeem_random(vessel, b)["balance"] == 90


def test_test_accounts_can_draw_as_often_as_they_like(vessel, real_students):
    cid = _student(vessel, "example.com")
    _points(vessel, cid, 100)
    assert rd.draw_status(vessel, cid) == {"can_draw": True, "next_draw_at": "", "exempt": True}
    for expected in (90, 80, 70):
        assert rd.redeem_random(vessel, cid)["balance"] == expected


def test_http_draw_is_429_with_the_comeback_time_and_status_flag(world, real_students, monkeypatch):
    owner, _ = world
    _prize(owner, limit_type="repeat", cost=10)
    _login(owner, STUDENT)                                      # aya@testschool.local is a real person here
    before = owner.get("/api/my/prizes", headers=HOST).get_json()
    assert before["can_draw"] is True and before["next_draw_at"] == ""
    assert _post(owner, "/api/my/prizes/draw").status_code == 200
    again = _post(owner, "/api/my/prizes/draw")
    assert again.status_code == 429
    body = again.get_json()
    assert body["code"] == "weekly_limit" and body["next_draw_at"]
    after = owner.get("/api/my/prizes", headers=HOST).get_json()
    assert after["can_draw"] is False and after["next_draw_at"] == body["next_draw_at"] and after["balance"] == 90


def test_profile_points_breakdown_separates_lifetime_redeemed_balance(world, real_students, monkeypatch):
    """Profile shows lifetime = balance + redeemed (spending must not shrink 'lifetime'); showcase points are separate."""
    import vessel_engine.routes.settings as settings
    seen = {}
    real = settings.render_vessel_template

    def spy(name, **ctx):
        if name == "profile.html":
            seen.update(ctx["points_breakdown"])
        return real(name, **ctx)
    monkeypatch.setattr(settings, "render_vessel_template", spy)
    monkeypatch.setattr(settings, "feature_enabled", lambda tenant, feature_id: True)
    owner, _ = world
    _prize(owner, limit_type="repeat", cost=30)
    _login(owner, STUDENT)
    assert _post(owner, "/api/my/prizes/draw").status_code == 200
    owner.get("/profile", headers=HOST)
    assert (seen["balance_pts"], seen["redeemed_pts"], seen["lifetime_pts"], seen["showcases_attended"]) == (70, 30, 100, 0)
    assert seen["total_pts"] == 70                     # unchanged key other vessels rely on
