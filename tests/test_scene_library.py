"""Scene Library: prompt pool CRUD (db + admin-only routes)."""
import sqlite3

import pytest

from vessel_engine.db import scene_prompts as sp

HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def db():
    return sqlite3.connect(':memory:')


def test_add_list_update_delete(db):
    a = sp.add_prompt(db, 'x', '  Two strangers   in an elevator ', 'Relationship')
    sp.add_prompt(db, 'x', 'Beach', 'Location')
    rows = sp.list_prompts(db, 'x')
    assert [r['category'] for r in rows] == ['Location', 'Relationship']
    assert rows[1]['text'] == 'Two strangers in an elevator'  # whitespace collapsed
    assert sp.update_prompt(db, 'x', a, text='Three strangers', is_active=False) is True
    assert [r['text'] for r in sp.list_prompts(db, 'x', include_inactive=False)] == ['Beach']
    assert sp.delete_prompt(db, 'x', a) is True and sp.delete_prompt(db, 'x', a) is False
    assert sp.update_prompt(db, 'x', 'ghost', text='x') is False


@pytest.mark.parametrize('text,cat', [('', 'Prompt'), ('   ', 'Prompt'), ('x' * 301, 'Prompt'), ('ok', 'Nonsense')])
def test_validation(db, text, cat):
    with pytest.raises(ValueError):
        sp.add_prompt(db, 'x', text, cat)


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


def test_routes_crud(owner_client):
    r = owner_client.post('/api/scenes/add', headers=HOST, json={'text': 'A haunted laundromat', 'category': 'Location'})
    assert r.get_json()['ok'] is True
    pid = r.get_json()['id']
    listed = owner_client.get('/api/scenes', headers=HOST).get_json()
    assert [p['text'] for p in listed['prompts']] == ['A haunted laundromat'] and 'Emotion' in listed['categories']
    assert owner_client.post(f'/api/scenes/{pid}/update', headers=HOST, json={'is_active': False}).get_json()['ok']
    assert owner_client.get('/api/scenes', headers=HOST).get_json()['prompts'][0]['is_active'] is False
    assert owner_client.post('/api/scenes/add', headers=HOST, json={'text': '', 'category': 'Prompt'}).status_code == 400
    assert owner_client.post(f'/api/scenes/{pid}/delete', headers=HOST).get_json()['ok'] is True
    assert owner_client.post(f'/api/scenes/{pid}/delete', headers=HOST).status_code == 404


def test_routes_require_login(client):
    assert client.post('/api/scenes/add', headers=HOST, json={'text': 'x'}).status_code in (401, 302, 403, 404)
