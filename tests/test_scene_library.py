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


def test_teacher_changes_only_own_prompts():
    from vessel_engine.db.scene_prompts import can_change as c
    teacher, sm, owner = {'identity_type': 'teacher'}, {'identity_type': 'stage_manager'}, {'identity_type': 'owner', 'is_owner': 1}
    assert c(teacher, 'p1', 'p1') and not c(teacher, 'p1', 'p2') and not c(teacher, None, None)
    assert c(sm, 'x', 'anyone') and c(owner, 'x', 'anyone')
    assert not c({'identity_type': 'student'}, 'p1', 'p1')
    # an owner previewing Teacher gets teacher rights, not owner rights
    assert not c({'identity_type': 'teacher', 'is_owner': 1}, 'p1', 'p2')


def test_seed_prompts_is_idempotent_and_ownerless(db):
    items = [{'category': 'Location', 'text': 'Elevator ride'}, {'category': 'Emotion', 'text': 'Smug'}]
    sp.add_prompt(db, 'x', 'elevator  RIDE', 'Location', 'someone')
    assert sp.seed_prompts(db, 'x', items) == {'added': 1, 'skipped': 1}
    assert sp.seed_prompts(db, 'x', items) == {'added': 0, 'skipped': 2}
    owners = {r['text']: r.get('created_by') for r in sp.list_prompts(db, 'x', with_owner=True)}
    assert owners['Smug'] is None


def test_improvazilla_seed_file_is_valid():
    import os
    items = sp.load_seed_file(os.path.join('instances', 'improvazilla'))
    assert len(items) == 64 and not {i['text'] for i in items} & {'Elevator', 'Frenemies'}
    assert sp.seed_prompts(sqlite3.connect(':memory:'), 'x', items)['added'] == 64   # every entry passes validation


def test_seed_route_without_a_seed_file_is_404(owner_client):
    assert owner_client.post('/api/scenes/seed-starter', headers=HOST).status_code == 404


def test_bulk_delete_and_seed_only_into_empty_library(db):
    ids = [sp.add_prompt(db, 'x', f'p{i}', 'Prompt') for i in range(3)]
    assert sp.delete_prompts(db, 'x', ids[:2] + ['ghost', ids[0]]) == 2
    assert [r['text'] for r in sp.list_prompts(db, 'x')] == ['p2']


def test_bulk_delete_route_and_validation(owner_client):
    a = owner_client.post('/api/scenes/add', headers=HOST, json={'text': 'One', 'category': 'Prompt'}).get_json()['id']
    b = owner_client.post('/api/scenes/add', headers=HOST, json={'text': 'Two', 'category': 'Prompt'}).get_json()['id']
    assert owner_client.post('/api/scenes/bulk-delete', headers=HOST, json={'ids': []}).status_code == 400
    assert owner_client.post('/api/scenes/bulk-delete', headers=HOST, json={'ids': [a, b]}).get_json()['deleted'] == 2
    assert owner_client.get('/api/scenes', headers=HOST).get_json()['prompts'] == []
