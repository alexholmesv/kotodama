"""CSRF protection (MASTER_PLAN 13.1): enforced in the admin + opted-in vessels, injected client script."""
import re

import pytest

ADMIN_LOGIN = '/test_admin/login'
TOKEN_META = re.compile(r'<meta name="csrf-token" content="([^"]+)">')
REJECTED_TEXT = 'not trusted'


@pytest.fixture()
def csrf_app(flask_app):
    flask_app.config['WTF_CSRF_ENABLED'] = True
    return flask_app


@pytest.fixture()
def csrf_client(csrf_app):
    with csrf_app.test_client() as c:
        yield c


def _page_token(client, path=ADMIN_LOGIN, **kwargs) -> str:
    html = client.get(path, **kwargs).get_data(as_text=True)
    match = TOKEN_META.search(html)
    assert match, 'no csrf meta tag injected'
    return match.group(1)


def test_admin_post_without_token_is_rejected(csrf_client):
    response = csrf_client.post(ADMIN_LOGIN, data={'email': 'x@y.z', 'password': 'nope'})
    assert response.status_code == 400
    assert REJECTED_TEXT in response.get_data(as_text=True)


def test_rejection_is_json_for_api_style_requests(csrf_client):
    response = csrf_client.post(ADMIN_LOGIN, json={'a': 1}, headers={'Accept': 'application/json'})
    assert response.status_code == 400
    assert response.get_json()['csrf'] is True


def test_admin_post_with_form_token_passes_the_guard(csrf_client):
    token = _page_token(csrf_client)
    response = csrf_client.post(ADMIN_LOGIN, data={'email': 'x@y.z', 'password': 'nope', 'csrf_token': token})
    assert REJECTED_TEXT not in response.get_data(as_text=True)


def test_admin_post_with_header_token_passes_the_guard(csrf_client):
    token = _page_token(csrf_client)
    response = csrf_client.post(ADMIN_LOGIN, data={'email': 'x@y.z', 'password': 'nope'}, headers={'X-CSRFToken': token})
    assert REJECTED_TEXT not in response.get_data(as_text=True)


def test_token_from_another_session_is_rejected(csrf_app):
    with csrf_app.test_client() as first, csrf_app.test_client() as second:
        stolen = _page_token(first)
        response = second.post(ADMIN_LOGIN, data={'email': 'x@y.z', 'password': 'nope', 'csrf_token': stolen})
        assert response.status_code == 400


def test_get_requests_are_never_blocked(csrf_client):
    assert csrf_client.get(ADMIN_LOGIN).status_code == 200


def test_admin_page_loads_the_client_script(csrf_client):
    html = csrf_client.get(ADMIN_LOGIN).get_data(as_text=True)
    assert '/static/kotodama-csrf.js' in html
    assert html.count('name="csrf-token"') == 1


def test_client_script_is_served(csrf_client):
    response = csrf_client.get('/static/kotodama-csrf.js')
    assert response.status_code == 200
    assert b'X-CSRFToken' in response.data


def test_enforcement_follows_the_vessel_list(csrf_app, provisioned_vessel, monkeypatch):
    host = {'base_url': 'http://testschool.localhost'}
    monkeypatch.setenv('CSRF_ENFORCED_VESSELS', 'testschool')
    with csrf_app.test_client() as c:
        blocked = c.post('/login', data={'email': 'a@b.c'}, **host)
    assert blocked.status_code == 400 and REJECTED_TEXT in blocked.get_data(as_text=True)

    monkeypatch.setenv('CSRF_ENFORCED_VESSELS', 'someone-else')
    with csrf_app.test_client() as c:
        open_vessel = c.post('/login', data={'email': 'a@b.c'}, **host)
    assert REJECTED_TEXT not in open_vessel.get_data(as_text=True)


def test_switched_off_config_disables_the_guard(flask_app):
    assert flask_app.config['WTF_CSRF_ENABLED'] is False
    with flask_app.test_client() as c:
        response = c.post(ADMIN_LOGIN, data={'email': 'x@y.z', 'password': 'nope'})
    assert REJECTED_TEXT not in response.get_data(as_text=True)


@pytest.mark.parametrize('env, expected', [('production', 404), ('development', 200)])
def test_debug_env_is_hidden_in_production(client, monkeypatch, env, expected):
    monkeypatch.setenv('ENV', env)
    assert client.get('/debug-env').status_code == expected
