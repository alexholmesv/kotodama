"""Only a vessel owner may add a Stage Manager; Stage Managers add Teachers and Students.

Covers POST /api/person/create (the Add Performer form) and the helper behind it.
"""
import pytest

HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'
SM_EMAIL = 'sm@testschool.local'
SM_PASSWORD = 'StageManagerPass123!'


def _login(client, email: str, password: str) -> None:
    client.post('/login', data={'email': email, 'password': password}, headers=HOST)


def _create(client, email: str, identity: str, password: str = SM_PASSWORD):
    return client.post(
        '/api/person/create',
        json={'name': 'New Person', 'email': email, 'identity': identity, 'password': password},
        headers=HOST,
    )


@pytest.fixture()
def owner_client(client, vessel_owner):
    _, _, owner_password = vessel_owner
    _login(client, OWNER_EMAIL, owner_password)
    return client


@pytest.fixture()
def sm_client(owner_client):
    """The same test client, re-signed in as a Stage Manager the owner just created.

    One client is reused on purpose: a second client opened while the first one's
    request context is still alive finds the cached tenant DB already closed.
    """
    assert _create(owner_client, SM_EMAIL, 'stage_manager').status_code == 200
    owner_client.get('/logout', headers=HOST)
    _login(owner_client, SM_EMAIL, SM_PASSWORD)
    return owner_client


@pytest.mark.parametrize('identity', ['student', 'teacher', 'stage_manager'])
def test_owner_can_create_every_role(owner_client, identity):
    response = _create(owner_client, f'{identity}@testschool.local', identity)
    assert response.status_code == 200
    assert response.get_json()['ok'] is True


def test_stage_manager_cannot_create_stage_manager(sm_client):
    response = _create(sm_client, 'second.sm@testschool.local', 'stage_manager')
    assert response.status_code == 403
    assert response.get_json()['ok'] is False


@pytest.mark.parametrize('identity', ['student', 'teacher'])
def test_stage_manager_can_create_teacher_and_student(sm_client, identity):
    assert _create(sm_client, f'by.sm.{identity}@testschool.local', identity).status_code == 200


def test_owner_can_switch_to_every_view(owner_client):
    for role in ('stage_manager', 'teacher', 'student', 'owner'):
        assert owner_client.get(f'/switch-role/{role}', headers=HOST).status_code == 302
