"""Dojo switcher over HTTP: what each person sees, switching, and cross-dojo denial."""
import pytest

from vessel_engine.modules.multi_branch import db as bdb
from vessel_engine.modules.multi_branch import membership as m
from vessel_engine.modules.showcases.tests.test_routes import (  # noqa: F401 - fixtures + helpers
    HOST, PASSWORD, _feature_on, _post, owner)

STUDENT = "aya@testschool.local"
STAFF = "sm@testschool.local"


def _login(client, email, password=PASSWORD):
    client.get("/logout", headers=HOST)
    assert client.post("/login", data={"email": email, "password": password}, headers=HOST).status_code in (200, 302)


def _client_id(flask_app, tenant, email):
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        return _db(tenant).execute(f"SELECT id FROM {_p(tenant)}_clients WHERE email = ?", (email,)).fetchone()[0]


@pytest.fixture()
def world(owner, flask_app, provisioned_vessel):
    """Owner signed in; karate + jojutsu; Aya trains in karate only; a stage manager runs jojutsu."""
    tenant = provisioned_vessel[0]
    for email, name, identity in ((STUDENT, "Aya Sato", "student"), (STAFF, "Sora Ito", "stage_manager")):
        assert _post(owner, "/api/person/create", name=name, email=email, identity=identity,
                     password=PASSWORD).status_code == 200
    with flask_app.app_context():
        karate = bdb.create_branch(tenant, "Ranai Karate", watermark="空手道")
        jojutsu = bdb.create_branch(tenant, "Ranai Jojutsu")
        m.add_link(tenant, m.MEMBERS, karate["id"], _client_id(flask_app, tenant, STUDENT))
        m.add_link(tenant, m.STAFF, jojutsu["id"], _client_id(flask_app, tenant, STAFF))
    return owner, karate, jojutsu


def _mine(client):
    response = client.get("/api/branches/mine", headers=HOST)
    assert response.status_code == 200
    return response.get_json()


class TestMine:
    def test_owner_sees_both_and_runs_current(self, world):
        owner, _, jojutsu = world
        body = _mine(owner)
        assert [b["name"] for b in body["branches"]] == ["Ranai Jojutsu", "Ranai Karate"]
        assert body["current"]["id"] == jojutsu["id"] and body["can_manage_current"] is True

    def test_student_lands_in_their_only_dojo(self, world, client):
        _, karate, _ = world
        _login(client, STUDENT)
        body = _mine(client)
        assert [b["id"] for b in body["branches"]] == [karate["id"]]
        assert body["current"]["watermark"] == "空手道" and body["can_manage_current"] is False

    def test_staff_sees_only_the_dojo_they_run(self, world, client):
        _, _, jojutsu = world
        _login(client, STAFF)
        body = _mine(client)
        assert [b["id"] for b in body["branches"]] == [jojutsu["id"]] and body["can_manage_current"] is True


class TestSwitch:
    def test_owner_switches_and_choice_sticks(self, world):
        owner, karate, _ = world
        response = _post(owner, "/branch/switch", branch_id=karate["id"])
        assert response.status_code == 200 and response.get_json()["current"]["id"] == karate["id"]
        assert _mine(owner)["current"]["id"] == karate["id"]

    def test_form_switch_redirects_to_safe_next_only(self, world):
        owner, karate, jojutsu = world
        response = owner.post("/branch/switch", headers=HOST, data={"branch_id": karate["id"], "next": "/members"})
        assert response.status_code == 302 and response.headers["Location"].endswith("/members")
        for bad in ("//evil.example", "https://evil.example", "/\\evil"):
            response = owner.post("/branch/switch", headers=HOST, data={"branch_id": jojutsu["id"], "next": bad})
            assert response.headers["Location"].endswith("/dashboard")

    @pytest.mark.parametrize("who", [STUDENT, STAFF])
    def test_cannot_switch_into_someone_elses_dojo(self, world, client, who):
        _, karate, jojutsu = world
        _login(client, who)
        own = _mine(client)["current"]["id"]
        other = jojutsu["id"] if own == karate["id"] else karate["id"]
        assert _post(client, "/branch/switch", branch_id=other).status_code == 403
        assert _post(client, "/branch/switch", branch_id="nope").status_code == 403
        assert _mine(client)["current"]["id"] == own

    def test_signed_out_cannot_use_routes(self, world, client):
        client.get("/logout", headers=HOST)
        assert client.get("/api/branches/mine", headers=HOST).status_code in (302, 401, 403)


def test_feature_off_hides_the_routes(world, monkeypatch):
    import vessel_engine.modules._registry as registry
    owner, karate, _ = world
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
    assert owner.get("/api/branches/mine", headers=HOST).status_code == 404
    assert _post(owner, "/branch/switch", branch_id=karate["id"]).status_code == 404



def test_pages_render_with_branch_context(world, monkeypatch, provisioned_vessel):
    """With multi_branch on in the Runes, renderer.py hands every page the branch_context."""
    from jinja2 import Template
    from shared_backend.services.tenant_service import toggle_feature
    owner, _, jojutsu = world
    toggle_feature(provisioned_vessel[0]["vessel_slug"], "multi_branch", True)
    seen, original_render = {}, Template.render

    def spy(self, *args, **kwargs):
        if "branch_context" in kwargs:
            seen["current"] = kwargs["branch_context"]["current"]["id"]
        return original_render(self, *args, **kwargs)

    monkeypatch.setattr(Template, "render", spy)
    assert owner.get("/dashboard", headers=HOST).status_code == 200
    assert seen.get("current") == jojutsu["id"]
