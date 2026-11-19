"""The showcase block of GET /api/class/<id>/summary (used by the class summary and Attendance page)."""
from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, PASSWORD, _feature_on, _post, class_id, owner)
from vessel_engine.modules.showcases.tests.test_routes_showcase import (  # noqa: F401
    SATURDAYS, _attend, _login, _url, setup)


def _summary(client, setup, day):
    return client.get(f"/api/class/{setup['class_id']}/summary?date={day}", headers=HOST).get_json()


def test_unit_numbers_for_every_student_on_a_day_inside_the_unit(owner, setup):
    _attend(setup, SATURDAYS[:2])
    block = _summary(owner, setup, SATURDAYS[2])["showcase"]
    assert block["unit"]["name"] == "January" and block["can_override"] is True
    student = block["students"][setup["client_id"]]
    assert (student["attended"], student["required"], student["to_go"]) == (2, 4, 2)
    assert student["status"] == "cannot_qualify" and student["overridden"] is False
    assert block["counts"]["signed_up"] == 0


def test_override_shows_up_as_eligible(owner, setup):
    _post(owner, _url(setup, "override"), client_id=setup["client_id"], enabled=True)
    student = _summary(owner, setup, SATURDAYS[0])["showcase"]["students"][setup["client_id"]]
    assert (student["status"], student["overridden"]) == ("eligible", True)


def test_nothing_when_there_is_no_unit_for_the_day_or_no_date(owner, setup):
    assert _summary(owner, setup, "2026-06-06")["showcase"] is None
    assert owner.get(f"/api/class/{setup['class_id']}/summary", headers=HOST).get_json()["showcase"] is None


def test_nothing_when_the_class_has_showcases_switched_off(owner, setup):
    _post(owner, f"/api/class/{setup['class_id']}/showcases/switch", enabled=False)
    assert _summary(owner, setup, SATURDAYS[0])["showcase"] is None


def test_nothing_when_the_module_is_off(owner, setup, monkeypatch):
    import vessel_engine.modules._registry as registry
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
    assert _summary(owner, setup, SATURDAYS[0])["showcase"] is None


def test_a_teacher_sees_the_numbers_but_cannot_override(owner, setup, flask_app):
    assert _post(owner, "/api/person/create", name="T", email="teacher@testschool.local",
                 identity="teacher", password=PASSWORD).status_code == 200
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        _db(setup["tenant"]).execute(f"UPDATE {_p(setup['tenant'])}_classes SET instructor = 'T' WHERE id = ?",
                                     (setup["class_id"],))
        _db(setup["tenant"]).commit()
    _login(owner, "teacher@testschool.local", PASSWORD)
    block = _summary(owner, setup, SATURDAYS[0])["showcase"]
    assert block is not None and block["can_override"] is False
