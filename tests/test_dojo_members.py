"""DojoDesk members list (Phase 22.2.2, 2026-12-19): who is listed, filters, the active switch, and who may open it."""
import shutil
import uuid
from pathlib import Path

import pytest

from vessel_engine.dojo_members import filter_members

ROOT = Path(__file__).resolve().parent.parent
HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'
MANAGER_EMAIL = 'admin@testschool.local'
PASSWORD = 'StudentPass123!'
BLUE = {'id': '5kyu', 'label': '5 Kyu'}


def _member(name, email='', grade=None, active=True):
    return {'full_name': name, 'email': email, 'grade': grade, 'is_active': active}


class TestFilters:
    PEOPLE = [_member('Ana García', 'ana@x.com', BLUE), _member('Joan Puig', 'joan@x.com', None, active=False)]

    def _names(self, **filters):
        return [m['full_name'] for m in filter_members(self.PEOPLE, **filters)]

    def test_no_filter_keeps_everyone(self):
        assert len(self._names()) == 2

    def test_search_ignores_case_and_accents(self):
        assert self._names(q=' garcia ') == ['Ana García'] and self._names(q='JOAN@') == ['Joan Puig']

    def test_grade_and_no_grade(self):
        assert self._names(grade='5kyu') == ['Ana García'] and self._names(grade='none') == ['Joan Puig']

    def test_status(self):
        assert self._names(status='active') == ['Ana García'] and self._names(status='inactive') == ['Joan Puig']
        assert len(self._names(status='nonsense')) == 2


@pytest.fixture()
def dojos(flask_app, provisioned_vessel, vessel_owner, seeded_platform):
    """The test school as a vessel with two dojos: Ana and Joan train in Karate, Pol in Jojutsu."""
    tenant, prefix = provisioned_vessel
    shutil.copytree(ROOT / 'instances' / 'dojodesk' / 'templates',
                    Path(seeded_platform) / 'instances' / tenant['vessel_slug'] / 'templates', dirs_exist_ok=True)
    from database import open_platform_db
    from shared_backend.services.tenant_service import get_tenant_config, update_tenant_config
    from vessel_engine.db._helpers import _db
    from vessel_engine.modules.multi_branch import db as bdb, membership as m
    with flask_app.app_context():
        features = {**(get_tenant_config(tenant).get('features') or {}), 'multi_branch': True}
        update_tenant_config(tenant['vessel_slug'], {'features': features})
        db = open_platform_db()
        db.execute("UPDATE vessels SET elemental_affinity = 'dojo' WHERE vessel_slug = ?", (tenant['vessel_slug'],))
        db.commit()
        db.close()
        ids = {'Ana': str(uuid.uuid4()), 'Joan': str(uuid.uuid4()), 'Pol': str(uuid.uuid4())}
        vdb = _db(tenant)
        for name, client_id in ids.items():
            vdb.execute(f"INSERT INTO {prefix}_clients (id, full_name, email, identity) VALUES (?, ?, ?, 'student')",
                        (client_id, f'{name} Test', f'{name.lower()}@x.com'))
        vdb.commit()
        karate = _branch_id(bdb.create_branch(tenant, name='A Karate'))
        jojutsu = _branch_id(bdb.create_branch(tenant, name='B Jojutsu'))
        for name, branch in (('Ana', karate), ('Joan', karate), ('Pol', jojutsu)):
            m.add_link(tenant, m.MEMBERS, branch, ids[name])
    return tenant, prefix, ids, {'karate': karate, 'jojutsu': jojutsu}


def _branch_id(created):
    return created['id'] if isinstance(created, dict) else created


def _login(client, email, password):
    client.get('/logout', headers=HOST)
    client.post('/login', data={'email': email, 'password': password}, headers=HOST)
    return client


@pytest.fixture()
def owner_client(client, vessel_owner, dojos):
    return _login(client, OWNER_EMAIL, vessel_owner[2])


def _page(client, path='/members'):
    response = client.get(path, headers=HOST)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _is_active(flask_app, dojos, name):
    from vessel_engine.db._helpers import _db
    tenant, prefix, ids, _ = dojos
    with flask_app.app_context():
        return _db(tenant).execute(f"SELECT is_active FROM {prefix}_clients WHERE id = ?", (ids[name],)).fetchone()[0]


class TestMembersPage:
    def test_lists_only_the_current_dojo(self, owner_client, dojos):
        body = _page(owner_client)
        assert 'Ana Test' in body and 'Joan Test' in body and 'Pol Test' not in body
        owner_client.post('/branch/switch', data={'branch_id': dojos[3]['jojutsu']}, headers=HOST)
        body = _page(owner_client)
        assert 'Pol Test' in body and 'Ana Test' not in body

    def test_filters_come_from_the_address(self, owner_client):
        body = _page(owner_client, '/members?q=joan')
        assert 'Joan Test' in body and 'Ana Test' not in body and '1 of 2 members' in body
        assert 'No members match these filters.' in _page(owner_client, '/members?grade=5kyu')

    def test_newest_promotion_is_the_grade_shown(self, owner_client, flask_app, dojos):
        """Promotion ids are random: the newest date decides, not the highest id."""
        from vessel_engine.db._helpers import _db
        from vessel_engine.dojo_dashboard import _latest_promotions
        tenant, prefix, ids, _ = dojos
        with flask_app.app_context():
            db = _db(tenant)
            for promo_id, belt, day in (('zzz', 'white', '2025-01-01'), ('aaa', 'blue', '2026-01-01')):
                db.execute(f"INSERT INTO {prefix}_belt_promotions (id, client_id, to_belt, promoted_at) VALUES (?, ?, ?, ?)",
                           (promo_id, ids['Ana'], belt, day))
            db.commit()
            assert _latest_promotions(tenant)[ids['Ana']]['to_belt'] == 'blue'

    def test_switching_a_member_inactive_and_back(self, owner_client, flask_app, dojos):
        url = f"/members/{dojos[2]['Ana']}/active"
        response = owner_client.post(f'{url}?q=ana', data={'active': '0'}, headers=HOST)
        assert response.headers['Location'].endswith('/members?q=ana') and not _is_active(flask_app, dojos, 'Ana')
        assert 'Ana Test is now inactive.' in _page(owner_client)
        owner_client.post(url, data={'active': '1'}, headers=HOST)
        assert _is_active(flask_app, dojos, 'Ana')

    def test_a_member_of_another_dojo_is_not_found(self, owner_client, flask_app, dojos):
        response = owner_client.post(f"/members/{dojos[2]['Pol']}/active", data={'active': '0'}, headers=HOST)
        assert response.status_code == 404 and _is_active(flask_app, dojos, 'Pol')


@pytest.fixture()
def manager_client(owner_client, flask_app, dojos):
    """An admin who runs Jojutsu and only trains in Karate."""
    from database import fetch_one
    from vessel_engine.db._helpers import _db
    from vessel_engine.modules.multi_branch import membership as m
    tenant, prefix, _, branches = dojos
    created = owner_client.post('/api/person/create', headers=HOST, json={
        'name': 'Admin Test', 'email': MANAGER_EMAIL, 'identity': 'manager', 'password': PASSWORD})
    assert created.status_code == 200
    with flask_app.app_context():
        row = fetch_one(f"SELECT id FROM {prefix}_clients WHERE email = ?", (MANAGER_EMAIL,), db=_db(tenant))
        m.add_link(tenant, m.MEMBERS, branches['karate'], row['id'])
        m.add_link(tenant, m.STAFF, branches['jojutsu'], row['id'])
    return _login(owner_client, MANAGER_EMAIL, PASSWORD)


class TestAccess:
    def test_admin_only_manages_their_own_dojo(self, manager_client, flask_app, dojos):
        _, _, ids, branches = dojos
        manager_client.post('/branch/switch', data={'branch_id': branches['karate']}, headers=HOST)
        assert manager_client.get('/members', headers=HOST).status_code == 403
        assert manager_client.post(f"/members/{ids['Ana']}/active", data={'active': '0'}, headers=HOST).status_code == 403
        assert 'href="/members' not in _page(manager_client, '/dashboard')
        manager_client.post('/branch/switch', data={'branch_id': branches['jojutsu']}, headers=HOST)
        body = _page(manager_client)
        assert 'Pol Test' in body and 'Admin Test' in body
        assert 'href="/members' in _page(manager_client, '/dashboard')

    def test_student_is_refused(self, owner_client):
        owner_client.post('/api/person/create', headers=HOST, json={
            'name': 'Kid', 'email': 'kid@testschool.local', 'identity': 'student', 'password': PASSWORD})
        _login(owner_client, 'kid@testschool.local', PASSWORD)
        assert owner_client.get('/members', headers=HOST).status_code == 403
