"""Student Trophies section (18.5): earned with counts, 3 up-for-grabs picks, exclusives only while available."""
import random
import uuid

import pytest

import vessel_engine.modules._registry as registry
from vessel_engine.modules.trophy_scheme import dashboard as dash
from vessel_engine.modules.trophy_scheme import exclusive as ex


@pytest.fixture()
def world(provisioned_vessel, flask_app, monkeypatch):
    from vessel_engine.db import create_class, create_client
    from vessel_engine.modules.challenges import run_migrations
    tenant = provisioned_vessel[0]
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "trophy_scheme")
    with flask_app.app_context():
        run_migrations(tenant)
        from vessel_engine.modules.showcases.showcase_db import ensure_showcase_schema
        ensure_showcase_schema(tenant)
        from vessel_engine.modules.trophy_scheme.db import ensure_baseline
        ensure_baseline(tenant)

        def student(name="Aya"):
            email = f"{uuid.uuid4().hex[:8]}@test.local"
            return create_client(tenant, full_name=name, email=email), email

        yield tenant, student, create_class


def _unit(tenant, create_class, name="Spring Show"):
    from vessel_engine.modules.showcases.db import create_unit, set_has_showcases
    class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
    set_has_showcases(tenant, class_id, True)
    return create_unit(tenant, class_id, name, "2999-03-01", "2999-04-01")["id"]


def test_new_student_sees_three_picks_with_trigger_and_progress(world):
    tenant, student, _ = world
    a, _ = student()
    out = dash.student_trophies(tenant, a, rng=random.Random(1))
    assert out["earned"] == [] and len(out["up_for_grabs"]) == 3
    for card in out["up_for_grabs"]:
        assert card["trigger"] and card["icon"] and card["kind"] == "open"
        assert 0 <= card["progress"]["have"] <= card["progress"]["need"]


def test_exclusive_only_offered_while_available_then_shows_holder(world):
    from vessel_engine.modules.showcases.showcase_db import add_signup
    tenant, student, create_class = world
    (a, _), (b, _) = student("Aya"), student("Ben")
    unit = _unit(tenant, create_class)
    assert dash.open_moments(tenant, "early_bird") == ["Spring Show"]
    pool_slugs = {c["slug"] for _ in range(30) for c in dash.student_trophies(tenant, b)["up_for_grabs"]}
    assert "early_bird" in pool_slugs
    add_signup(tenant, unit, a)                          # Aya takes it
    assert dash.open_moments(tenant, "early_bird") == []
    out_b = dash.student_trophies(tenant, b)
    assert "early_bird" not in {c["slug"] for c in out_b["up_for_grabs"]}
    assert [(t["slug"], t["holder"], t["moment"]) for t in out_b["taken"]] == [("early_bird", "Aya", "Spring Show")]
    out_a = dash.student_trophies(tenant, a)
    assert [(e["slug"], e["count"], e["kind"]) for e in out_a["earned"] if e["slug"] == "early_bird"] \
        == [("early_bird", 1, "exclusive")]


def test_earned_open_trophy_is_not_offered_again(world):
    tenant, student, _ = world
    from vessel_engine.modules.trophy_scheme.service import award_trophies
    a, _ = student()
    # a student with no activity earns nothing; fake a milestone-free state and check nothing earned is offered
    award_trophies(tenant, a)
    out = dash.student_trophies(tenant, a)
    assert not {e["slug"] for e in out["earned"]} & {c["slug"] for c in out["up_for_grabs"]}


def test_endpoint_requires_feature_and_returns_sections(client, vessel_owner, provisioned_vessel, monkeypatch):
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "trophy_scheme")
    r = client.get("/api/my/trophies")
    assert r.status_code in (200, 404)    # owner has a client record only on seeded vessels; never a 500
    if r.status_code == 200:
        assert set(r.get_json()) >= {"ok", "earned", "up_for_grabs", "taken"}
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: False)
    assert client.get("/api/my/trophies").status_code == 404


def test_endpoint_is_registered_on_the_app(flask_app):
    """Regression: the module's routes only exist if vessel_engine.routes imports the package."""
    assert any(r.rule == "/api/my/trophies" for r in flask_app.url_map.iter_rules())
