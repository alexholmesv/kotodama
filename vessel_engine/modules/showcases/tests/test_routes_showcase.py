"""Showcase details, sign-ups, overrides and the student's own cards, over HTTP."""
import pytest

from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, OWNER_EMAIL, PASSWORD, WINTER, _create, _feature_on, _post, class_id, owner)

SATURDAYS = ["2026-01-03", "2026-01-10", "2026-01-17", "2026-01-24", "2026-01-31"]  # 70% of 5 -> 4
STUDENT_EMAIL = "student@testschool.local"


def _login(client, email, password):
    client.get("/logout", headers=HOST)
    assert client.post("/login", data={"email": email, "password": password}, headers=HOST).status_code in (200, 302)


@pytest.fixture()
def setup(owner, class_id, flask_app, provisioned_vessel, vessel_owner):
    """Showcases on, a January unit, an enrolled student record. Returns a dict; owner is signed in."""
    tenant = provisioned_vessel[0]
    assert _post(owner, f"/api/class/{class_id}/showcases/switch", enabled=True).status_code == 200
    unit = _create(owner, class_id, name="January", start_date="2026-01-01", end_date="2026-01-31").get_json()["unit"]
    assert _post(owner, "/api/person/create", name="Aya Sato", email=STUDENT_EMAIL,
                 identity="student", password=PASSWORD).status_code == 200
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        client_id = _db(tenant).execute(f"SELECT id FROM {_p(tenant)}_clients WHERE email = ?",
                                        (STUDENT_EMAIL,)).fetchone()[0]
        _db(tenant).execute(f"INSERT INTO {_p(tenant)}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                            ("enr-" + client_id, client_id, class_id))
        _db(tenant).commit()
    return {"unit": unit, "client_id": client_id, "tenant": tenant, "class_id": class_id,
            "app": flask_app, "owner_password": vessel_owner[2]}


def _attend(setup, days):
    from vessel_engine.db.attendance_state import set_attendance
    with setup["app"].app_context():
        for day in days:
            set_attendance(setup["tenant"], setup["client_id"], setup["class_id"], "present", day)


def _as_student(owner):
    _login(owner, STUDENT_EMAIL, PASSWORD)


def _as_owner(owner, setup):
    _login(owner, OWNER_EMAIL, setup["owner_password"])


def _url(setup, tail):
    return f"/api/showcase-units/{setup['unit']['id']}/{tail}"


class TestStaffShowcase:
    def test_save_date_venue_notes_then_read_them_back_in_the_overview(self, owner, setup):
        saved = _post(owner, _url(setup, "showcase"), show_date="2026-04-05", venue="Tokyo Comedy Store",
                      notes="Doors 18:30").get_json()
        assert saved["showcase"]["show_date"] == "2026-04-05"
        overview = owner.get(_url(setup, "overview"), headers=HOST).get_json()
        assert overview["showcase"]["venue"] == "Tokyo Comedy Store"
        assert [s["full_name"] for s in overview["students"]] == ["Aya Sato"]
        assert overview["counts"]["signed_up"] == 0

    def test_blank_date_is_tba_and_bad_input_is_a_400(self, owner, setup):
        assert _post(owner, _url(setup, "showcase"), show_date="", venue="Hall").get_json()["showcase"]["show_date"] is None
        assert _post(owner, _url(setup, "showcase"), show_date="soon").status_code == 400

    def test_unknown_unit_is_a_404(self, owner, setup):
        assert _post(owner, "/api/showcase-units/nope/showcase", venue="x").status_code == 404
        assert owner.get("/api/showcase-units/nope/overview", headers=HOST).status_code == 404

    def test_close_and_reopen_need_a_real_boolean(self, owner, setup):
        assert _post(owner, _url(setup, "signups/close"), closed="yes").status_code == 400
        assert _post(owner, _url(setup, "signups/close"), closed=True).get_json()["showcase"]["signups_closed"] == 1
        assert _post(owner, _url(setup, "signups/close"), closed=False).get_json()["showcase"]["signups_closed"] == 0


class TestOverride:
    def test_override_marks_eligible_and_tells_the_student_once(self, owner, setup, flask_app):
        assert _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled=True).get_json()["changed"] is True
        assert _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled=True).get_json()["changed"] is False
        student = owner.get(_url(setup, "overview"), headers=HOST).get_json()["students"][0]
        assert (student["overridden"], student["status"]) == (True, "eligible")
        from vessel_engine.db.comms import get_inbox_messages
        with flask_app.app_context():
            assert len(get_inbox_messages(setup["tenant"], STUDENT_EMAIL)) == 1
        assert _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled=False).get_json()["changed"] is True

    def test_override_needs_client_and_boolean(self, owner, setup):
        assert _post(owner, _url(setup, "override"), enabled=True).status_code == 400
        assert _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled="yes").status_code == 400


class TestStudentFlow:
    def test_not_eligible_student_sees_progress_and_cannot_sign_up(self, owner, setup):
        _attend(setup, SATURDAYS[:2])
        _as_student(owner)
        card = owner.get("/api/my/showcases", headers=HOST).get_json()["cards"][0]
        assert (card["class_name"], card["status"], card["can_sign_up"]) == ("Long Form", "cannot_qualify", False)  # January is over: 3 missed
        assert (card["progress"]["attended"], card["progress"]["required"], card["progress"]["to_go"]) == (2, 4, 2)
        response = _post(owner, _url(setup, "signup"))
        assert response.status_code == 400 and "not eligible" in response.get_json()["error"]

    def test_eligible_student_signs_up_and_withdraws(self, owner, setup):
        _attend(setup, SATURDAYS[:4])
        _as_student(owner)
        card = owner.get("/api/my/showcases", headers=HOST).get_json()["cards"][0]
        assert (card["status"], card["can_sign_up"], card["progress"]["streak"]) == ("eligible", True, 4)
        assert _post(owner, _url(setup, "signup")).get_json()["changed"] is True
        assert _post(owner, _url(setup, "signup")).get_json()["changed"] is False
        assert owner.get("/api/my/showcases", headers=HOST).get_json()["cards"][0]["signed_up"] is True
        assert _post(owner, _url(setup, "withdraw")).get_json()["changed"] is True
        assert _post(owner, _url(setup, "withdraw")).get_json()["changed"] is False

    def test_closed_signups_block_signing_up_and_withdrawing_but_staff_can_remove(self, owner, setup):
        _attend(setup, SATURDAYS[:4])
        _as_student(owner)
        assert _post(owner, _url(setup, "signup")).status_code == 200
        _as_owner(owner, setup)
        assert _post(owner, _url(setup, "signups/close"), closed=True).status_code == 200
        _as_student(owner)
        assert _post(owner, _url(setup, "withdraw")).status_code == 400
        assert owner.get("/api/my/showcases", headers=HOST).get_json()["cards"][0]["can_sign_up"] is False
        _as_owner(owner, setup)
        assert _post(owner, _url(setup, "signups/remove"), client_id=setup["client_id"]).get_json()["removed"] is True
        _as_student(owner)
        assert _post(owner, _url(setup, "signup")).status_code == 400  # closed

    def test_an_override_lets_a_student_with_no_attendance_sign_up(self, owner, setup):
        _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled=True)
        _as_student(owner)
        assert _post(owner, _url(setup, "signup")).get_json()["changed"] is True

    def test_class_with_showcases_switched_off_shows_no_cards_and_refuses_sign_up(self, owner, setup):
        _post(owner, f"/api/class/{setup['class_id']}/showcases/switch", enabled=False)
        _as_student(owner)
        assert owner.get("/api/my/showcases", headers=HOST).get_json()["cards"] == []
        assert _post(owner, _url(setup, "signup")).status_code == 404


class TestPermissions:
    def test_student_cannot_use_staff_routes(self, owner, setup):
        _as_student(owner)
        assert owner.get(_url(setup, "overview"), headers=HOST).status_code == 403
        for tail, body in (("showcase", {"venue": "x"}), ("signups/close", {"closed": True}),
                           ("override", {"client_id": setup["client_id"], "enabled": True})):
            assert _post(owner, _url(setup, tail), **body).status_code == 403

    def test_teacher_reads_the_overview_but_cannot_change(self, owner, setup):
        assert _post(owner, "/api/person/create", name="T", email="teacher@testschool.local",
                     identity="teacher", password=PASSWORD).status_code == 200
        _login(owner, "teacher@testschool.local", PASSWORD)
        assert owner.get(_url(setup, "overview"), headers=HOST).status_code == 200
        assert _post(owner, _url(setup, "showcase"), venue="x").status_code == 403
        assert _post(owner, _url(setup, "signups/close"), closed=True).status_code == 403


def test_feature_off_hides_the_new_routes(owner, setup, monkeypatch):
    import vessel_engine.modules._registry as registry
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
    assert owner.get(_url(setup, "overview"), headers=HOST).status_code == 404
    assert owner.get("/api/my/showcases", headers=HOST).status_code == 404

