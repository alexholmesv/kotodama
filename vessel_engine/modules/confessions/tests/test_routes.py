"""Confessions: anonymous submit, owner-only reading, hide, and no access-log line."""
from types import SimpleNamespace

import pytest

HOST = {"Host": "testschool.localhost"}
OWNER_EMAIL = "owner@testschool.local"


@pytest.fixture(autouse=True)
def _feature_on(monkeypatch):
    import vessel_engine.modules._registry as registry
    import vessel_engine.modules.confessions.routes as routes
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: True)
    monkeypatch.setattr(routes, "feature_enabled", lambda tenant, feature_id: True)


def _submit(client, **payload):
    return client.post("/api/confessions", headers=HOST, json={"adult": True, "body": "hola", **payload})


def _login(client, vessel_owner):
    client.post("/login", data={"email": OWNER_EMAIL, "password": vessel_owner[2]}, headers=HOST)


def test_visitor_can_submit_without_signing_in(client, provisioned_vessel):
    response = _submit(client)
    assert response.get_json() == {"ok": True}
    assert response.headers["X-Anonymous"] == "1"


@pytest.mark.parametrize("payload", [{"adult": False}, {"body": "   "}, {"body": "x" * 281}, {"body": 5}])
def test_invalid_submissions_are_rejected(client, provisioned_vessel, payload):
    assert _submit(client, **payload).status_code == 400


@pytest.mark.parametrize("url", ["/api/confessions", "/api/confessions/screen"])
def test_visitor_cannot_read_entries(client, provisioned_vessel, url):
    assert client.get(url, headers=HOST).status_code == 401


def test_visitor_cannot_hide(client, provisioned_vessel):
    response = client.post("/api/confessions/1/visibility", headers=HOST, json={"hidden": True})
    assert response.status_code == 401


def test_owner_hides_and_restores(client, vessel_owner, provisioned_vessel):
    _submit(client, body="primera")
    _login(client, vessel_owner)
    entry = client.get("/api/confessions/screen", headers=HOST).get_json()["items"][0]
    assert entry["body"] == "primera"
    url = f"/api/confessions/{entry['id']}/visibility"
    client.post(url, headers=HOST, json={"hidden": True})
    assert client.get("/api/confessions/screen", headers=HOST).get_json()["items"] == []
    assert client.get("/api/confessions", headers=HOST).get_json()["items"][0]["hidden"] == 1
    client.post(url, headers=HOST, json={"hidden": False})
    assert len(client.get("/api/confessions/screen", headers=HOST).get_json()["items"]) == 1


def test_visitor_cannot_delete(client, provisioned_vessel):
    response = client.post("/api/confessions/delete-all", headers=HOST, json={"confirm": True})
    assert response.status_code == 401


def test_owner_deletes_everything(client, vessel_owner, provisioned_vessel):
    _submit(client)
    _login(client, vessel_owner)
    assert client.post("/api/confessions/delete-all", headers=HOST, json={}).status_code == 400
    client.post("/api/confessions/delete-all", headers=HOST, json={"confirm": True})
    assert client.get("/api/confessions", headers=HOST).get_json()["items"] == []


@pytest.mark.parametrize("headers, logged", [([("X-Anonymous", "1")], False), ([], True)])
def test_access_log_skips_anonymous(monkeypatch, headers, logged):
    from gunicorn.glogging import Logger
    from shared_backend.utils.anonymous_logging import AnonymousAwareLogger
    calls = []
    monkeypatch.setattr(Logger, "access", lambda *args: calls.append(args))
    AnonymousAwareLogger.access(object.__new__(AnonymousAwareLogger),
                                SimpleNamespace(headers=headers), None, {}, None)
    assert bool(calls) is logged


def test_no_backup_marker_skips_the_vessel(tmp_path):
    from scripts.backup_databases import find_vessel_databases
    for slug in ('kept', 'skipped'):
        (tmp_path / slug).mkdir()
        (tmp_path / slug / f'{slug}.db').touch()
    (tmp_path / 'skipped' / '.no-backup').touch()
    assert list(find_vessel_databases(tmp_path)) == ['kept']


def test_operator_can_open_every_page(client, vessel_owner, provisioned_vessel, flask_app):
    import shutil
    from pathlib import Path
    pages = Path(flask_app.root_path, 'instances', 'kinkfession', 'templates')
    target = Path(flask_app.config.get('INSTANCES_DIR', 'instances'), 'testschool', 'templates')
    shutil.copytree(pages, target, dirs_exist_ok=True)
    assert client.get("/confesar", headers=HOST).status_code == 200
    assert client.get("/login", headers=HOST).status_code == 200
    _login(client, vessel_owner)
    for url in ("/dashboard", "/pantalla", "/moderar"):
        assert client.get(url, headers=HOST).status_code == 200
