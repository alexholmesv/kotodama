"""The Showcases dashboard data and its routes (the page template itself is checked in Chrome)."""
from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, _feature_on, _post)
from vessel_engine.modules.showcases.tests.test_routes_showcase import (  # noqa: F401
    SATURDAYS, _as_owner, _as_student, _attend, class_id, owner, setup)


def _overview(client):
    return client.get("/api/showcases/overview", headers=HOST)


class TestDashboardApi:
    def test_class_with_showcases_lists_its_unit_with_counts_and_showcase(self, owner, setup):
        _post(owner, f"/api/showcase-units/{setup['unit']['id']}/showcase", show_date="2026-04-05", venue="Hall")
        _attend(setup, SATURDAYS[:4])
        body = _overview(owner).get_json()
        card = next(c for c in body["classes"] if c["id"] == setup["class_id"])
        assert body["can_edit"] is True and card["has_showcases"] is True
        unit = card["units"][0]
        assert unit["name"] == "January" and unit["showcase"]["venue"] == "Hall"
        assert unit["counts"]["eligible"] == 1 and unit["counts"]["signed_up"] == 0
        assert unit["total_sessions"] == 5

    def test_class_with_showcases_off_has_no_units(self, owner, setup):
        assert _post(owner, f"/api/class/{setup['class_id']}/showcases/switch", enabled=False).status_code == 200
        card = next(c for c in _overview(owner).get_json()["classes"] if c["id"] == setup["class_id"])
        assert card["has_showcases"] is False and card["units"] == []


class TestDashboardPermissions:
    def test_student_gets_403_on_page_and_api(self, owner, setup):
        _as_student(owner)
        assert owner.get("/showcases", headers=HOST).status_code == 403
        assert _overview(owner).status_code == 403

    def test_feature_off_is_a_404(self, owner, setup, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, module_id: False)
        assert _overview(owner).status_code == 404
        assert owner.get("/showcases", headers=HOST).status_code == 404


class TestStudentOverview:
    """What the student dashboard section shows: hidden without a showcase class; attended = signed up and date passed."""

    def test_enabled_false_when_no_enrolled_class_has_showcases(self, owner, setup):
        from vessel_engine.modules.showcases.overview import my_showcase_overview
        assert _post(owner, f"/api/class/{setup['class_id']}/showcases/switch", enabled=False).status_code == 200
        with setup["app"].app_context():
            view = my_showcase_overview(setup["tenant"], setup["client_id"], "2026-03-01")
        assert view["enabled"] is False and view["cards"] == [] and view["summary"]["attended"] == 0

    def test_signed_up_showcase_counts_as_attended_once_its_date_has_passed(self, owner, setup):
        from vessel_engine.modules.showcases.overview import my_showcase_overview
        from vessel_engine.modules.showcases.showcase_db import add_signup, save_showcase
        _attend(setup, SATURDAYS[:4])
        with setup["app"].app_context():
            save_showcase(setup["tenant"], setup["unit"]["id"], "2026-04-05", "Hall", "")
            add_signup(setup["tenant"], setup["unit"]["id"], setup["client_id"])
            before = my_showcase_overview(setup["tenant"], setup["client_id"], "2026-04-04")
            after = my_showcase_overview(setup["tenant"], setup["client_id"], "2026-04-05")
        assert (before["summary"]["attended"], before["summary"]["signed_up"], before["past"]) == (0, 1, [])
        assert (after["summary"]["attended"], after["summary"]["signed_up"]) == (1, 0)
        assert after["past"][0]["venue"] == "Hall" and after["summary"]["points"] > 0
