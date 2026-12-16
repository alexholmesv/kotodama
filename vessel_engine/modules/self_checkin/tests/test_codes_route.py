"""GET /api/checkin-codes/today (2026-12-16): who sees which class's attendance code on their dashboard."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import vessel_engine.modules._registry as registry
from vessel_engine.modules.self_checkin import service as svc
from vessel_engine.modules.showcases.tests.test_routes import HOST, OWNER_EMAIL, PASSWORD, _post

TZ = ZoneInfo("Asia/Tokyo")


@pytest.fixture()
def school(vessel_owner, flask_app, provisioned_vessel, monkeypatch):
    """Tuesday 10 Nov 2026, 18:40: Tess (teacher) teaches "Mine" at 19:00, Sam (stage manager) teaches "Sams" at 19:30."""
    from vessel_engine.db import create_class
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "self_checkin")
    monkeypatch.setattr(svc, "now_local", lambda now=None: datetime(2026, 11, 10, 18, 40, tzinfo=TZ))
    tenant = provisioned_vessel[0]
    owner = flask_app.test_client()
    owner.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    for name, identity in (("Aya", "student"), ("Tess", "teacher"), ("Sam", "stage_manager")):
        assert _post(owner, "/api/person/create", name=name, email=f"{name.lower()}@codes.local",
                     identity=identity, password=PASSWORD).status_code == 200
    with flask_app.app_context():
        from vessel_engine.modules.self_checkin import run_migrations
        run_migrations(tenant)
        mine = create_class(tenant, name="Mine", instructor="Tess", schedule_day="Tuesday", schedule_time="19:00")
        sams = create_class(tenant, name="Sams", instructor="Sam", schedule_day="Tuesday", schedule_time="19:30")
    return {"mine": mine, "sams": sams}


def _get(flask_app, name):
    client = flask_app.test_client()
    client.post("/login", data={"email": f"{name}@codes.local", "password": PASSWORD}, headers=HOST)
    return client.get("/api/checkin-codes/today", headers=HOST)


def test_teacher_sees_only_their_own_class(school, flask_app):
    body = _get(flask_app, "tess").get_json()
    assert [(c["class_id"], c["mine"], c["state"]) for c in body["classes"]] == [(school["mine"], True, "staff_only")]
    assert body["classes"][0]["code"]


def test_stage_manager_sees_every_class_with_their_own_first(school, flask_app):
    rows = _get(flask_app, "sam").get_json()["classes"]
    assert [(c["class_id"], c["mine"]) for c in rows] == [(school["sams"], True), (school["mine"], False)]
    assert all(c["code"] for c in rows)        # 18:40 is within an hour of both starts


def test_students_get_nothing(school, flask_app):
    assert _get(flask_app, "aya").status_code == 403



def test_kamisama_sees_every_class_but_teaches_none(school, flask_app, vessel_owner, monkeypatch):
    """ImprovazApp's KamiSama (demo owner) is a super user: sees every class, never "YOUR CLASS" (Alex, 2026-12-16)."""
    monkeypatch.setenv("TEST_ACCOUNT_EMAILS", OWNER_EMAIL)
    client = flask_app.test_client()
    client.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    rows = client.get("/api/checkin-codes/today", headers=HOST).get_json()["classes"]
    assert {c["class_id"] for c in rows} == {school["mine"], school["sams"]} and not any(c["mine"] for c in rows)


def test_plain_owner_sees_every_class_but_none_as_their_own(school, flask_app, vessel_owner):
    client = flask_app.test_client()
    client.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)
    rows = client.get("/api/checkin-codes/today", headers=HOST).get_json()["classes"]
    assert len(rows) == 2 and not any(c["mine"] for c in rows)
