"""Unlinking a member from a Meetup alias must leave them listed and linkable again (owner bug, 2026-11-11)."""
import pytest

HOST = {'Host': 'testschool.localhost'}
DAY = '2026-11-12'


@pytest.fixture()
def world(client, vessel_owner, provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Unlink Lab', schedule_day='Thursday', schedule_time='19:30')
        me = create_client(t, full_name='Alexander Holmes', email='alex.unlink@test.local')
    _, _, pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': pw}, headers=HOST)
    return client, cid, me


def _aliases(c):
    return c.get('/api/backstage/meetup-aliases', headers=HOST).get_json()


def _post(c, url, body):
    return c.post(url, headers=HOST, json=body).get_json()


@pytest.mark.parametrize('alias, signup', [('Alex H', 'Alex H'), ('Alexander Holmes', 'Alexander Holmes'),
                                           ('Alex H', 'Alexander Holmes')])
def test_member_stays_listed_after_unlink_and_can_relink(world, alias, signup):
    c, cid, me = world
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': alias})['ok']
    c.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid, 'date': DAY, 'csv': f'Name,Guests\n{signup},1\n'})
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': ''})['ok']
    data = _aliases(c)
    mine = [p for p in data['people'] if p['id'] == me]
    assert len(mine) == 1 and mine[0]['alias'] is None            # still in the Performer table, Not linked
    # and a brand new alias can be set again
    res = _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': 'Brand New ID'})
    assert res['ok'] and [p for p in _aliases(c)['people'] if p['id'] == me][0]['alias'] == 'Brand New ID'


def test_unlink_frees_signup_named_like_the_member_so_it_can_move(world):
    """Owner bug 2: a Meetup name equal to the member's full name stayed glued to them after UNLINK."""
    c, cid, me = world
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': 'Alex H'})['ok']
    c.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid, 'date': DAY, 'csv': 'Name,Guests\nAlexander Holmes,0\n'})
    assert [p for p in _aliases(c)['people'] if p['id'] == me][0]['signups'] == 1   # matched by full name
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': ''})['ok']
    data = _aliases(c)
    assert [p for p in data['people'] if p['id'] == me][0]['signups'] == 0
    assert any(u['meetup_name'] == 'Alexander Holmes' for u in data['unmatched'])


def test_release_frees_full_name_signups_when_no_alias_is_set(world):
    """Owner bug 2b: already-unlinked member whose sign-up is held by their real name can still release it."""
    c, cid, me = world
    c.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid, 'date': DAY, 'csv': 'Name,Guests\nAlexander Holmes,0\n'})
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': ''})['detached'] == 0   # plain save never detaches
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': '', 'release': True})['detached'] == 1
    assert any(u['meetup_name'] == 'Alexander Holmes' for u in _aliases(c)['unmatched'])


def test_release_frees_signups_even_after_the_member_was_renamed(world, provisioned_vessel, flask_app):
    """Owner bug 2c (production): member renamed after matching, alias already cleared; sign-up kept an old name."""
    c, cid, me = world
    c.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid, 'date': DAY, 'csv': 'Name,Guests\nAlexander Holmes,1\n'})
    assert [p for p in _aliases(c)['people'] if p['id'] == me][0]['signups'] == 1
    # the member is renamed (as happened on production), so neither alias nor full name matches the sign-up
    from vessel_engine.db import update_client
    with flask_app.app_context():
        update_client(provisioned_vessel[0], me, full_name='KamiSama')
    assert _post(c, '/api/person/meetup-name', {'person_id': me, 'meetup_name': '', 'release': True})['detached'] == 1
    assert any(u['meetup_name'] == 'Alexander Holmes' for u in _aliases(c)['unmatched'])
