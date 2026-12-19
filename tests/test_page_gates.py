"""Old shared pages that change data are staff-only (2026-12-16 DojoDesk audit).

Before, /members/new, /classes/new and /belt_system/promote (and their aliases) only
required a sign-in, so a student could add members, create classes and record belt
promotions, and the roster list showed every member's contact details to students.
2026-12-19: editing or deactivating a member or trainer (/members/<id>, /trainers/<id>) had the same gap.
"""
import pytest

HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'
STUDENT_EMAIL = 'kid@testschool.local'
PASSWORD = 'StudentPass123!'

STAFF_ONLY_GET = ['/members', '/clients', '/students', '/members/new', '/clients/new', '/students/new',
                  '/classes/new', '/schedule/new', '/belt_system/promote']
STAFF_ONLY_POST = {
    '/members/new': {'full_name': 'Sneaky Add'},
    '/members/any-id': {'full_name': 'Sneaky Edit', 'deactivate': '1'},
    '/students/any-id': {'full_name': 'Sneaky Edit'},
    '/trainers/new': {'full_name': 'Sneaky Trainer'},
    '/trainers/any-id': {'full_name': 'Sneaky Edit'},
    '/members/any-id/active': {'active': '0'},
    '/classes/new': {'name': 'Sneaky Class'},
    '/belt_system/promote': {'client_id': 'x', 'to_belt': 'Black'},
}


def _login(client, email, password):
    client.get('/logout', headers=HOST)
    client.post('/login', data={'email': email, 'password': password}, headers=HOST)


@pytest.fixture()
def owner_client(client, vessel_owner):
    _login(client, OWNER_EMAIL, vessel_owner[2])
    return client


@pytest.fixture()
def student_client(owner_client):
    response = owner_client.post('/api/person/create', headers=HOST, json={
        'name': 'Kid', 'email': STUDENT_EMAIL, 'identity': 'student', 'password': PASSWORD})
    assert response.status_code == 200
    _login(owner_client, STUDENT_EMAIL, PASSWORD)
    return owner_client


@pytest.mark.parametrize('path', STAFF_ONLY_GET)
def test_student_cannot_open(student_client, path):
    assert student_client.get(path, headers=HOST).status_code == 403


@pytest.mark.parametrize('path,form', list(STAFF_ONLY_POST.items()))
def test_student_cannot_submit(student_client, path, form):
    assert student_client.post(path, data=form, headers=HOST).status_code == 403


@pytest.mark.parametrize('path', ['/members', '/members/new', '/classes/new'])
def test_owner_is_not_refused(owner_client, path):
    assert owner_client.get(path, headers=HOST).status_code != 403


def test_page_this_vessel_type_lacks_is_404_not_500(owner_client):
    """The test vessel is a school: it has no belt page, so the page does not exist for it."""
    assert owner_client.get('/belt_system', headers=HOST).status_code == 404
