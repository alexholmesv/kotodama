"""Edit / deactivate / delete a class (Improvazilla class CRUD)."""
import pytest

HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


@pytest.fixture()
def cid(provisioned_vessel, flask_app):
    from vessel_engine.db import create_class
    with flask_app.app_context():
        return create_class(provisioned_vessel[0], name='Mgmt Lab', schedule_day='Monday', schedule_time='19:00')


def _ids(flask_app, tenant, **kw):
    from vessel_engine.db import get_classes
    with flask_app.app_context():
        return [c['id'] for c in get_classes(tenant, **kw)]


def test_min_attendees_updates_and_validates(owner_client, cid, flask_app, provisioned_vessel):
    ok = owner_client.post(f'/api/class/{cid}/update', headers=HOST, json={'min_attendees': 8})
    assert ok.get_json()['ok'] is True
    from vessel_engine.db import get_class
    with flask_app.app_context():
        assert get_class(provisioned_vessel[0], cid)['min_attendees'] == 8
    for bad in (0, 'x'):
        assert owner_client.post(f'/api/class/{cid}/update', headers=HOST, json={'min_attendees': bad}).status_code == 400


def test_deactivate_then_reactivate(owner_client, cid, flask_app, provisioned_vessel):
    t = provisioned_vessel[0]
    assert owner_client.post(f'/api/class/{cid}/set-active', headers=HOST, json={'active': False}).get_json()['is_active'] == 0
    assert cid not in _ids(flask_app, t) and cid in _ids(flask_app, t, include_inactive=True)
    owner_client.post(f'/api/class/{cid}/set-active', headers=HOST, json={'active': True})
    assert cid in _ids(flask_app, t)


def test_remove_hides_everywhere_but_keeps_row(owner_client, cid, flask_app, provisioned_vessel):
    t = provisioned_vessel[0]
    assert owner_client.post(f'/api/class/{cid}/remove', headers=HOST).get_json()['ok'] is True
    assert cid not in _ids(flask_app, t, include_inactive=True)
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        n = _db(t).execute(f"SELECT COUNT(*) FROM {_p(t)}_classes WHERE id = ?", (cid,)).fetchone()[0]
    assert n == 1


def test_requires_login(client, cid):
    assert client.post(f'/api/class/{cid}/remove', headers=HOST).status_code in (401, 302, 403)
