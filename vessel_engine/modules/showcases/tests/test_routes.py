"""Showcase unit routes: behaviour, validation and who may do what."""
import pytest

HOST = {"Host": "testschool.localhost"}
OWNER_EMAIL = "owner@testschool.local"
PASSWORD = "StaffPassword123!"
WINTER = {"name": "Winter", "start_date": "2026-01-01", "end_date": "2026-03-31"}


@pytest.fixture(autouse=True)
def _feature_on(monkeypatch):
    """The test vessel has no showcases flag; enable it (see test_feature_off_hides_the_routes)."""
    import vessel_engine.modules._registry as registry
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: True)


@pytest.fixture()
def owner(client, vessel_owner, provisioned_vessel):
    _, _, owner_password = vessel_owner
    client.post("/login", data={"email": OWNER_EMAIL, "password": owner_password}, headers=HOST)
    return client


@pytest.fixture()
def class_id(provisioned_vessel, flask_app):
    from vessel_engine.db import create_class
    with flask_app.app_context():
        return create_class(provisioned_vessel[0], name="Long Form", schedule_day="Saturday",
                            schedule_time="14:00")


def _post(client, url, **body):
    return client.post(url, headers=HOST, json=body)


def _units_url(class_id):
    return f"/api/class/{class_id}/showcase-units"


def _create(client, class_id, **overrides):
    return _post(client, _units_url(class_id), **{**WINTER, **overrides})


def _sign_in_as(client, identity):
    """Owner creates the person, then the same client signs in as them (one client, see test_person_create_roles)."""
    email = f"{identity}@testschool.local"
    created = _post(client, "/api/person/create", name="Some Person", email=email,
                    identity=identity, password=PASSWORD)
    assert created.status_code == 200
    client.get("/logout", headers=HOST)
    client.post("/login", data={"email": email, "password": PASSWORD}, headers=HOST)


class TestOwnerFlow:
    def test_switch_create_list_update_delete(self, owner, class_id):
        assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).get_json() == \
            {"ok": True, "has_showcases": False, "units": []}
        assert _post(owner, f"/api/class/{class_id}/showcases/switch", enabled=True).get_json()["has_showcases"] is True

        unit = _create(owner, class_id).get_json()["unit"]
        assert (unit["threshold_type"], unit["threshold_value"]) == ("percent", 70)

        listed = owner.get(f"/api/class/{class_id}/showcases", headers=HOST).get_json()
        assert listed["has_showcases"] is True and [u["id"] for u in listed["units"]] == [unit["id"]]

        changed = _post(owner, f"/api/showcase-units/{unit['id']}/update",
                        threshold_type="sessions", threshold_value=8).get_json()["unit"]
        assert (changed["threshold_type"], changed["threshold_value"]) == ("sessions", 8)

        assert _post(owner, f"/api/showcase-units/{unit['id']}/delete").get_json() == {"ok": True}
        assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).get_json()["units"] == []

    def test_unit_comes_with_its_live_numbers(self, owner, class_id):
        unit = _create(owner, class_id, start_date="2026-01-01", end_date="2026-01-31").get_json()["unit"]
        # Saturdays 3, 10, 17, 24, 31 of January 2026 are in the past, so they count.
        assert (unit["total_sessions"], unit["required_sessions"], unit["unreachable"]) == (5, 4, False)

    def test_a_fixed_number_above_the_total_is_flagged_unreachable(self, owner, class_id):
        unit = _create(owner, class_id, start_date="2026-01-01", end_date="2026-01-31",
                       threshold_type="sessions", threshold_value=9).get_json()["unit"]
        assert unit["unreachable"] is True

    def test_switching_off_keeps_the_units(self, owner, class_id):
        _create(owner, class_id)
        _post(owner, f"/api/class/{class_id}/showcases/switch", enabled=False)
        assert len(owner.get(f"/api/class/{class_id}/showcases", headers=HOST).get_json()["units"]) == 1


class TestValidation:
    def test_overlap_is_a_400_with_a_readable_message(self, owner, class_id):
        _create(owner, class_id)
        response = _create(owner, class_id, name="Clash", start_date="2026-03-31", end_date="2026-04-30")
        assert response.status_code == 400 and "overlap" in response.get_json()["error"]

    @pytest.mark.parametrize("overrides", [
        {"name": ""}, {"start_date": "soon"}, {"end_date": "2025-12-31"},
        {"threshold_type": "percent", "threshold_value": 101}, {"threshold_type": "sessions", "threshold_value": 0},
    ])
    def test_invalid_unit_is_a_400(self, owner, class_id, overrides):
        assert _create(owner, class_id, **overrides).status_code == 400

    def test_missing_fields_are_a_400_not_a_crash(self, owner, class_id):
        assert _post(owner, _units_url(class_id)).status_code == 400

    def test_switch_needs_a_real_boolean(self, owner, class_id):
        assert _post(owner, f"/api/class/{class_id}/showcases/switch", enabled="yes").status_code == 400

    def test_update_with_nothing_to_change_is_a_400(self, owner, class_id):
        unit = _create(owner, class_id).get_json()["unit"]
        assert _post(owner, f"/api/showcase-units/{unit['id']}/update").status_code == 400

    def test_class_id_cannot_be_edited(self, owner, class_id):
        unit = _create(owner, class_id).get_json()["unit"]
        assert _post(owner, f"/api/showcase-units/{unit['id']}/update", class_id="x", name="Y").status_code == 200
        assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).get_json()["units"][0]["class_id"] == class_id


class TestNotFound:
    def test_unknown_class(self, owner):
        assert owner.get("/api/class/nope/showcases", headers=HOST).status_code == 404
        assert _post(owner, "/api/class/nope/showcases/switch", enabled=True).status_code == 404
        assert _create(owner, "nope").status_code == 404

    def test_unknown_unit(self, owner):
        assert _post(owner, "/api/showcase-units/nope/update", name="X").status_code == 404
        assert _post(owner, "/api/showcase-units/nope/delete").status_code == 404


class TestPermissions:
    def test_teacher_can_read_but_not_change(self, owner, class_id):
        unit = _create(owner, class_id).get_json()["unit"]
        _sign_in_as(owner, "teacher")
        assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).status_code == 200
        assert _create(owner, class_id, name="Spring", start_date="2026-04-01",
                       end_date="2026-06-30").status_code == 403
        assert _post(owner, f"/api/showcase-units/{unit['id']}/update", name="X").status_code == 403
        assert _post(owner, f"/api/showcase-units/{unit['id']}/delete").status_code == 403
        assert _post(owner, f"/api/class/{class_id}/showcases/switch", enabled=True).status_code == 403

    def test_student_can_do_nothing(self, owner, class_id):
        unit = _create(owner, class_id).get_json()["unit"]
        _sign_in_as(owner, "student")
        assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).status_code == 403
        assert _create(owner, class_id, name="Spring", start_date="2026-04-01",
                       end_date="2026-06-30").status_code == 403
        assert _post(owner, f"/api/showcase-units/{unit['id']}/delete").status_code == 403

    def test_stage_manager_can_change(self, owner, class_id):
        _sign_in_as(owner, "stage_manager")
        assert _create(owner, class_id).status_code == 200

    def test_signed_out_gets_nothing(self, client, provisioned_vessel, class_id):
        response = client.get(f"/api/class/{class_id}/showcases", headers=HOST)
        assert response.status_code != 200


def test_feature_off_hides_the_routes(owner, class_id, monkeypatch):
    import vessel_engine.modules._registry as registry
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
    assert owner.get(f"/api/class/{class_id}/showcases", headers=HOST).status_code == 404
    assert _create(owner, class_id).status_code == 404
