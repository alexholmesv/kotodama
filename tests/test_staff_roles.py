"""The engine's generic admin staff role (Phase 22.2.0c): `manager` has every right `stage_manager` has.

`stage_manager` stays the theatre vessels' stored name and keeps working; a vessel that does not
already use it never gets it written into its roster.
"""
import uuid

import pytest

from vessel_engine.staff_roles import ADMIN_TYPES, ROSTER_TYPES, admin_identity, is_admin, is_admin_type

HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'
MANAGER_EMAIL = 'admin@testschool.local'
PASSWORD = 'ManagerPass123!'


def _login(client, email, password):
    client.get('/logout', headers=HOST)
    client.post('/login', data={'email': email, 'password': password}, headers=HOST)


def _create(client, email, identity):
    return client.post('/api/person/create', headers=HOST,
                       json={'name': 'New Person', 'email': email, 'identity': identity, 'password': PASSWORD})


class TestHelpers:
    def test_both_names_are_admin(self):
        assert ADMIN_TYPES == {'manager', 'stage_manager'}
        assert is_admin_type('manager') and is_admin_type(' Stage_Manager ')
        assert not any(is_admin_type(t) for t in ('teacher', 'student', '', None))

    def test_roster_types(self):
        assert ROSTER_TYPES == {'student', 'teacher', 'manager', 'stage_manager'}

    def test_is_admin_uses_real_type_while_previewing(self):
        assert is_admin({'is_owner': 1, 'identity_type': 'student'})
        assert is_admin({'identity_type': 'student'}, original_type='manager')
        assert not is_admin({'identity_type': 'manager'}, original_type='teacher')
        assert not is_admin(None)


@pytest.fixture()
def owner_client(client, vessel_owner):
    _login(client, OWNER_EMAIL, vessel_owner[2])
    return client


@pytest.fixture()
def manager_client(owner_client):
    """Same client, signed in as a `manager` the owner just added (one client on purpose, see test_person_create_roles)."""
    assert _create(owner_client, MANAGER_EMAIL, 'manager').status_code == 200
    _login(owner_client, MANAGER_EMAIL, PASSWORD)
    return owner_client


class TestManagerOverHttp:
    def test_manager_passes_the_staff_gate(self, manager_client):
        for identity in ('student', 'teacher'):
            response = _create(manager_client, f'by.manager.{identity}@testschool.local', identity)
            assert response.status_code == 200, response.get_json()

    def test_manager_cannot_add_another_admin(self, manager_client):
        for identity in ('manager', 'stage_manager'):
            assert _create(manager_client, f'second.{identity}@testschool.local', identity).status_code == 403

    def test_student_is_refused_at_the_staff_gate(self, owner_client):
        assert _create(owner_client, 'kid@testschool.local', 'student').status_code == 200
        _login(owner_client, 'kid@testschool.local', PASSWORD)
        assert _create(owner_client, 'other@testschool.local', 'student').status_code == 403

    def test_manager_is_listed_as_admin_identity(self, owner_client, flask_app, provisioned_vessel):
        assert _create(owner_client, MANAGER_EMAIL, 'manager').status_code == 200
        tenant = provisioned_vessel[0]
        from vessel_engine.db import _db, _p
        with flask_app.app_context():
            row = _db(tenant).execute(f"SELECT identity FROM {_p(tenant)}_clients WHERE email = ?",
                                      (MANAGER_EMAIL,)).fetchone()
        assert row[0] == 'manager'


class TestAdminIdentity:
    def test_new_vessel_gets_manager(self, flask_app, provisioned_vessel):
        with flask_app.app_context():
            assert admin_identity(provisioned_vessel[0]) == 'manager'

    def test_vessel_already_using_stage_manager_keeps_it(self, flask_app, provisioned_vessel):
        tenant = provisioned_vessel[0]
        from vessel_engine.db import _db, _p
        with flask_app.app_context():
            db = _db(tenant)
            db.execute(f"INSERT INTO {_p(tenant)}_clients (id, full_name, email, identity) VALUES (?, ?, ?, ?)",
                       (str(uuid.uuid4()), 'Old SM', 'old.sm@testschool.local', 'stage_manager'))
            db.commit()
            assert admin_identity(tenant) == 'stage_manager'

    def test_owner_roster_row_is_manager_in_a_new_vessel(self, flask_app, provisioned_vessel):
        from vessel_engine.db import _db, _p
        from vessel_engine.db.owner_clients import ensure_owner_listed
        tenant = provisioned_vessel[0]
        with flask_app.app_context():
            assert ensure_owner_listed(tenant, {'email': 'boss@testschool.local', 'full_name': 'Boss'})
            row = _db(tenant).execute(f"SELECT identity FROM {_p(tenant)}_clients WHERE email = ?",
                                      ('boss@testschool.local',)).fetchone()
        assert row[0] == 'manager'
