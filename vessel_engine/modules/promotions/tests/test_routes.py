"""Promotions over HTTP: staff maintenance, student draw, tickets, and who may do what."""
import pytest

from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, OWNER_EMAIL, PASSWORD, _feature_on, _post, owner)

STUDENT = "aya@testschool.local"
OTHER = "ben@testschool.local"


def _login(client, email, password=PASSWORD):
    client.get("/logout", headers=HOST)
    assert client.post("/login", data={"email": email, "password": password}, headers=HOST).status_code in (200, 302)


def _make_student(owner, flask_app, tenant, email, name, points):
    assert _post(owner, "/api/person/create", name=name, email=email, identity="student", password=PASSWORD).status_code == 200
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = ? WHERE email = ?", (points, email))
        _db(tenant).commit()


@pytest.fixture()
def world(owner, flask_app, provisioned_vessel):
    """Owner signed in; two students (Aya 100 points, Ben 100 points). Returns the owner client + tenant."""
    tenant = provisioned_vessel[0]
    _make_student(owner, flask_app, tenant, STUDENT, "Aya Sato", 100)
    _make_student(owner, flask_app, tenant, OTHER, "Ben Ito", 100)
    return owner, tenant


def _prize(owner, **overrides):
    body = {"title": "Bring a friend free", "badge": "2-FOR-1", "cost": 30, "limit_type": "once", **overrides}
    return _post(owner, "/api/promotions/create", **body).get_json()["promotion"]


class TestStaffMaintenance:
    def test_create_list_update_hide_delete(self, world):
        owner, _ = world
        promo = _prize(owner)
        listed = owner.get("/api/promotions", headers=HOST).get_json()
        assert [p["id"] for p in listed["promotions"]] == [promo["id"]] and "ticket" in listed["icons"]
        assert _post(owner, f"/api/promotions/{promo['id']}/update", cost=45).get_json()["promotion"]["cost"] == 45
        assert _post(owner, f"/api/promotions/{promo['id']}/active", active=False).get_json()["promotion"]["active"] == 0
        assert _post(owner, f"/api/promotions/{promo['id']}/delete").get_json() == {"ok": True}
        assert owner.get("/api/promotions", headers=HOST).get_json()["promotions"] == []

    def test_bad_input_is_400_and_unknown_is_404(self, world):
        owner, _ = world
        bad = _post(owner, "/api/promotions/create", title="", badge="X", cost=5)
        assert bad.status_code == 400 and "Title" in bad.get_json()["error"]
        assert _post(owner, "/api/promotions/nope/update", cost=5).status_code == 404
        assert _post(owner, "/api/promotions/nope/active", active="yes").status_code == 400

    def test_students_cannot_use_staff_endpoints(self, world):
        owner, _ = world
        promo = _prize(owner)
        _login(owner, STUDENT)
        assert owner.get("/api/promotions", headers=HOST).status_code == 403
        assert _post(owner, "/api/promotions/create", title="x", badge="x", cost=1).status_code == 403
        assert _post(owner, f"/api/promotions/{promo['id']}/delete").status_code == 403
        assert owner.get("/api/promotions/redemptions", headers=HOST).status_code == 403

    def test_feature_off_hides_everything(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
        owner, _ = world
        assert owner.get("/api/promotions", headers=HOST).status_code == 404
        assert owner.get("/redeem-points", headers=HOST).status_code == 404


class TestStudentDraw:
    def test_draw_spends_points_returns_ticket_and_inboxes_it(self, world, flask_app):
        owner, tenant = world
        _prize(owner)
        _login(owner, STUDENT)
        mine = owner.get("/api/my/prizes", headers=HOST).get_json()
        assert (mine["balance"], len(mine["eligible"]), mine["tickets"]) == (100, 1, [])
        won = _post(owner, "/api/my/prizes/draw").get_json()
        assert (won["spent"], won["balance"], won["ticket"]["title"]) == (30, 70, "Bring a friend free")
        assert len(won["ticket"]["code"]) == 6 and won["ticket"]["code_display"][3] == "-"
        assert won["notified"]["inbox"] is True          # email False here: the test vessel has no email template
        from vessel_engine.db.comms import get_inbox_messages
        with flask_app.app_context():
            assert any(won["ticket"]["code_display"] in m["body"] for m in get_inbox_messages(tenant, STUDENT))
        after = owner.get("/api/my/prizes", headers=HOST).get_json()
        assert after["balance"] == 70 and [t["id"] for t in after["tickets"]] == [won["ticket"]["id"]]

    def test_not_enough_points_and_nothing_left_to_win(self, world):
        owner, _ = world
        _prize(owner, cost=500)
        _login(owner, STUDENT)
        short = _post(owner, "/api/my/prizes/draw")
        assert short.status_code == 400 and short.get_json()["code"] == "not_enough_points"
        assert owner.get("/api/my/prizes", headers=HOST).get_json()["balance"] == 100

    def test_once_only_prize_cannot_be_won_twice(self, world):
        owner, _ = world
        _prize(owner)
        _login(owner, STUDENT)
        assert _post(owner, "/api/my/prizes/draw").status_code == 200
        again = _post(owner, "/api/my/prizes/draw")
        assert again.status_code == 409 and again.get_json()["code"] == "nothing_to_win"
        assert owner.get("/api/my/prizes", headers=HOST).get_json()["balance"] == 70

    def test_account_without_student_record_gets_404(self, world, flask_app):
        owner, tenant = world
        from vessel_engine.db import _db, _p
        with flask_app.app_context():
            _db(tenant).execute(f"DELETE FROM {_p(tenant)}_clients WHERE email = ?", (OWNER_EMAIL,))
            _db(tenant).commit()
        res = owner.get("/api/my/prizes", headers=HOST)
        assert res.status_code == 404 and res.get_json()["code"] == "no_student_record"
        assert _post(owner, "/api/my/prizes/draw").status_code == 404

    def test_a_student_only_sees_their_own_tickets(self, world):
        owner, _ = world
        _prize(owner, limit_type="repeat")
        _login(owner, STUDENT)
        _post(owner, "/api/my/prizes/draw")
        _login(owner, OTHER)
        assert owner.get("/api/my/prizes", headers=HOST).get_json()["tickets"] == []


class TestTicketsForStaff:
    def test_lookup_and_mark_used_once(self, world):
        owner, _ = world
        _prize(owner)
        _login(owner, STUDENT)
        ticket = _post(owner, "/api/my/prizes/draw").get_json()["ticket"]
        _login(owner, OWNER_EMAIL, _owner_password(owner))
        found = owner.get(f"/api/promotions/tickets/lookup?code={ticket['code'].lower()}", headers=HOST).get_json()["ticket"]
        assert (found["id"], found["student_name"], found["used_at"], found["student_email"]) == (ticket["id"], "Aya Sato", None, STUDENT)
        first = _post(owner, f"/api/promotions/tickets/{ticket['id']}/used", used=True).get_json()
        assert first["changed"] is True and first["ticket"]["used_at"] and first["used_by"] == OWNER_EMAIL
        assert _post(owner, f"/api/promotions/tickets/{ticket['id']}/used", used=True).get_json()["changed"] is False
        listed = owner.get("/api/promotions/redemptions", headers=HOST).get_json()["redemptions"]
        assert (listed[0]["code"], bool(listed[0]["used_at"])) == (ticket["code"], True)
        assert owner.get("/api/promotions/tickets/lookup?code=NOPE00", headers=HOST).status_code == 404
        assert _post(owner, f"/api/promotions/tickets/{ticket['id']}/used", used="x").status_code == 400

    def test_students_cannot_mark_tickets_used(self, world):
        owner, _ = world
        _prize(owner)
        _login(owner, STUDENT)
        ticket = _post(owner, "/api/my/prizes/draw").get_json()["ticket"]
        assert _post(owner, f"/api/promotions/tickets/{ticket['id']}/used", used=True).status_code == 403
        assert owner.get(f"/api/promotions/tickets/lookup?code={ticket['code']}", headers=HOST).status_code == 403


def _owner_password(client):
    return _OWNER_PW["value"]


_OWNER_PW = {"value": ""}


@pytest.fixture(autouse=True)
def _remember_owner_password(vessel_owner):
    _OWNER_PW["value"] = vessel_owner[2]
