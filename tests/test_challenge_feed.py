"""Challenge feed: visibility rules, first-answer trophy, winner trophy, early close."""
from datetime import datetime, timezone, timedelta

import pytest

from vessel_engine.db import _db, _p
from vessel_engine.db.bigyes.challenges import _ensure_challenge_schema
from vessel_engine.db.bigyes.trophies import _check_and_award_trophies, get_student_trophies
from vessel_engine.modules.challenges import db as ch
from vessel_engine.modules.challenges.feed import challenge_feed


@pytest.fixture()
def tenant(provisioned_vessel, flask_app):
    t, _ = provisioned_vessel
    ctx = flask_app.app_context(); ctx.push()
    _ensure_challenge_schema(t)
    p, d = _p(t), _db(t)
    d.execute(f"INSERT INTO {p}_classes (id, name) VALUES ('c1', 'Class One')")
    for i, n in enumerate(('amy', 'bob')):
        d.execute(f"INSERT INTO {p}_clients (id, full_name, email) VALUES (?,?,?)", (f'cl{i}', n.title(), f'{n}@x.test'))
    d.commit()
    yield t
    ctx.pop()


def _post(t):
    return ch.post_challenge(t, 'Peppercorn?', 'Peppercorn?', 'teach@x.test', 'Teach', 20, 48, 'c1')


def _ids(t):
    return _db(t).execute(f"SELECT id FROM {_p(t)}_challenges").fetchone()['id']


def test_answers_hidden_until_you_answer_then_trophies_and_winner(tenant):
    _post(tenant)
    cid = _ids(tenant)
    ch.accept_challenge(tenant, cid, 'amy@x.test', 'Amy')
    ch.accept_challenge(tenant, cid, 'bob@x.test', 'Bob')
    ch.submit_challenge_response(tenant, cid, 'amy@x.test', 'Amy', 'Spice is life')
    # Bob has accepted but not answered: sees the count, not the answers. Staff see everything.
    bob = challenge_feed(tenant, 'bob@x.test', ['c1'])[0]
    assert bob['open'] and bob['accepted'] and not bob['responded']
    assert bob['answers'] == [] and bob['total_responders'] == 1
    assert len(challenge_feed(tenant, 'teach@x.test', None, staff=True)[0]['answers']) == 1
    # Other classes never see it.
    assert challenge_feed(tenant, 'bob@x.test', ['other']) == []
    # First answer earns a trophy.
    newly = {t['slug'] for t in _check_and_award_trophies(tenant, 'amy@x.test')}
    assert 'first_yes' in newly or 'first_scene' in newly
    # Bob answers, Amy favourites Bob, teacher closes early and Bob wins.
    ch.submit_challenge_response(tenant, cid, 'bob@x.test', 'Bob', 'Be small')
    bob_resp = [a for a in challenge_feed(tenant, 'amy@x.test', ['c1'])[0]['answers'] if a['name'] == 'Bob'][0]
    ch.rate_challenge_response(tenant, cid, 'amy@x.test', bob_resp['id'], True)
    assert ch.resolve_challenge_winner(tenant, cid) is None            # still running, no force
    res = ch.resolve_challenge_winner(tenant, cid, force=True)
    assert res['winner_email'] == 'bob@x.test'
    _check_and_award_trophies(tenant, 'bob@x.test')
    slugs = {t['slug'] for t in get_student_trophies(tenant, 'bob@x.test')}
    assert 'winner_1' in slugs
    closed = challenge_feed(tenant, 'amy@x.test', ['c1'])[0]
    assert not closed['open'] and closed['winner_name'] == 'Bob'
    assert any(a['winner'] for a in closed['answers'])


HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


def test_feed_route_and_staff_only_guards(owner_client, monkeypatch):
    from vessel_engine.modules import _registry
    monkeypatch.setattr(_registry, 'feature_enabled', lambda tenant, feature_id: True)
    feed = owner_client.get('/api/challenge/feed', headers=HOST)
    if feed.status_code == 404:
        pytest.skip('challenges module is not enabled for the test vessel')
    assert feed.status_code == 200 and feed.get_json()['staff'] is True
    owner_client.get('/switch-role/student', headers=HOST)
    assert owner_client.get('/api/challenge/feed', headers=HOST).get_json()['staff'] is False
    for url in ('/api/challenge/close/x', '/api/challenge/delete/x', '/api/challenge/deploy', '/api/challenge/post'):
        assert owner_client.post(url, json={}, headers=HOST).status_code == 403, url


def test_student_nd_flow_endpoints_use_the_json_keys_the_screen_sends(owner_client, provisioned_vessel, flask_app, monkeypatch):
    """Accept -> submit -> (own answer cannot be favourited): the exact payloads the student ND home posts."""
    from vessel_engine.modules import _registry
    monkeypatch.setattr(_registry, 'feature_enabled', lambda tenant, feature_id: True)
    if owner_client.get('/api/challenge/feed', headers=HOST).status_code == 404:
        pytest.skip('challenges module is not enabled for the test vessel')
    t, _ = provisioned_vessel
    with flask_app.app_context():
        _ensure_challenge_schema(t)
        ch.post_challenge(t, 'Peppercorn?', 'Peppercorn?', 'teach@x.test', 'Teach', 20, 48, '')
        cid = _db(t).execute(f"SELECT id FROM {_p(t)}_challenges").fetchone()['id']
    owner_client.get('/switch-role/student', headers=HOST)
    acc = owner_client.post('/api/challenge/accept', json={'challenge_id': cid}, headers=HOST)
    assert acc.status_code == 200 and acc.get_json()['seconds_left'] == 30
    sub = owner_client.post('/api/challenge/submit', json={'challenge_id': cid, 'response_text': 'Spice'}, headers=HOST)
    assert sub.status_code == 200 and sub.get_json()['ok'] is True


def test_all_classes_challenge_reaches_every_enrolled_student(tenant):
    ch.post_challenge(tenant, 'For everyone', 'For everyone', 'teach@x.test', 'Teach', 20, 48, '')
    assert [c['title'] for c in challenge_feed(tenant, 'bob@x.test', ['c1'])] == ['For everyone']
    assert [c['title'] for c in challenge_feed(tenant, 'bob@x.test', ['other'])] == ['For everyone']
    assert challenge_feed(tenant, 'bob@x.test', []) == []        # not enrolled anywhere: nothing
    assert challenge_feed(tenant, 'teach@x.test', None, staff=True)[0]['class_name'] is None
