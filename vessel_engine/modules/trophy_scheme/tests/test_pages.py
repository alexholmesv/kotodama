"""Trophies over HTTP: the student endpoint and the Backstage catalog page (18.5 / 18.6)."""
from vessel_engine.modules.promotions.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, STUDENT, _feature_on, _login, owner, world)


class TestMyTrophies:
    def test_student_gets_sections(self, world):
        owner, _ = world
        _login(owner, STUDENT)
        body = owner.get("/api/my/trophies", headers=HOST).get_json()
        assert body["ok"] and set(body) >= {"earned", "up_for_grabs", "taken"}
        assert len(body["up_for_grabs"]) == 3

    def test_feature_off_is_404(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: False)
        owner, _ = world
        _login(owner, STUDENT)
        assert owner.get("/api/my/trophies", headers=HOST).status_code == 404


class TestBackstagePage:
    def test_students_cannot_open_it(self, world):
        owner, _ = world
        _login(owner, STUDENT)
        assert owner.get("/backstage/trophies", headers=HOST).status_code == 403

    def test_feature_off_hides_it(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: False)
        owner, _ = world
        assert owner.get("/backstage/trophies", headers=HOST).status_code == 404

    def test_catalog_renders_for_the_owner(self, world, monkeypatch):
        """Template is the vessel's own; stub the renderer so the test needs no vessel checkout."""
        import vessel_engine.modules.trophy_scheme.routes as routes
        seen = {}
        monkeypatch.setattr(routes, "render_vessel_template", lambda name, **ctx: seen.update(name=name, **ctx) or "ok")
        owner, _ = world
        assert owner.get("/backstage/trophies", headers=HOST).status_code == 200
        assert seen["name"] == "trophies.html" and seen["active_page"] == "trophies"
        from vessel_engine.modules.trophy_scheme.config import TROPHIES
        assert len(seen["open_trophies"]) == len(TROPHIES) and [t["slug"] for t in seen["exclusives"]][0] == "early_bird"
        assert all(t["icon"] and t["description"] for t in seen["open_trophies"] + seen["exclusives"])
