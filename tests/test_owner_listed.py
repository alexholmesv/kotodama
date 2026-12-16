"""An owner is a listed member from the first visit, without opening the role switcher (Chris Wells ghost bug)."""
HOST = {'Host': 'testschool.localhost'}
OWNER = 'owner@testschool.local'


def _rows(flask_app, tenant):
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        return [tuple(r) for r in _db(tenant).execute(f"SELECT identity, is_active FROM {_p(tenant)}_clients WHERE lower(email) = ?", (OWNER,)).fetchall()]


def test_owner_gets_one_roster_row_on_first_visit(client, vessel_owner, provisioned_vessel, flask_app):
    tenant = provisioned_vessel[0]
    _, _, pw = vessel_owner
    client.post('/login', data={'email': OWNER, 'password': pw}, headers=HOST)
    assert client.get('/api/scenes', headers=HOST).status_code in (200, 403)   # any authenticated vessel request
    assert _rows(flask_app, tenant) == [('manager', 1)]   # new vessel: generic admin identity
    client.get('/api/scenes', headers=HOST)
    assert len(_rows(flask_app, tenant)) == 1                                   # idempotent


def test_existing_row_is_never_touched(flask_app, provisioned_vessel):
    from vessel_engine.db import _db, _p, create_client
    from vessel_engine.db.owner_clients import ensure_owner_listed
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        create_client(tenant, full_name='Owner Teacher', email=OWNER)
        db = _db(tenant)
        db.execute(f"UPDATE {_p(tenant)}_clients SET identity = 'teacher', is_active = 0 WHERE lower(email) = ?", (OWNER,))
        db.commit()
        assert ensure_owner_listed(tenant, {'email': OWNER.upper(), 'full_name': 'X'}) is False
    assert _rows(flask_app, tenant) == [('teacher', 0)]


def test_a_stage_manager_visit_lists_owners_who_never_logged_in(client, vessel_owner, provisioned_vessel, flask_app):
    """Chris Wells case: the owner never visited, but anyone opening the app lists him."""
    from vessel_engine.db.owner_clients import ensure_vessel_owners_listed
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        assert ensure_vessel_owners_listed(tenant) == 1
        assert ensure_vessel_owners_listed(tenant) == 0                         # idempotent
    assert _rows(flask_app, tenant) == [('manager', 1)]   # new vessel: generic admin identity
