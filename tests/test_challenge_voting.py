"""Challenge voting: voting outlives the answer window by a day, the most votes win, ties all win."""
from datetime import datetime, timedelta, timezone

import pytest

from vessel_engine.db import _db, _p
from vessel_engine.db.bigyes.challenges import _ensure_challenge_schema
from vessel_engine.modules.challenges import db as ch
from vessel_engine.modules.challenges.feed import challenge_feed
from vessel_engine.modules.challenges.voting import voting_deadline


@pytest.fixture()
def tenant(provisioned_vessel, flask_app):
    t, _ = provisioned_vessel
    ctx = flask_app.app_context(); ctx.push()
    _ensure_challenge_schema(t)
    p, d = _p(t), _db(t)
    d.execute(f"INSERT INTO {p}_classes (id, name) VALUES ('c1', 'Class One')")
    for i, n in enumerate(('amy', 'bob', 'cat')):
        d.execute(f"INSERT INTO {p}_clients (id, full_name, email, points) VALUES (?,?,?,0)", (f'cl{i}', n.title(), f'{n}@x.test'))
    d.commit()
    yield t
    ctx.pop()


def _setup(t, hours_after_expiry=None):
    ch.post_challenge(t, 'Peppercorn?', 'Peppercorn?', 'teach@x.test', 'Teach', 20, 48, 'c1')
    cid = _db(t).execute(f"SELECT id FROM {_p(t)}_challenges").fetchone()['id']
    for n in ('amy', 'bob', 'cat'):
        ch.accept_challenge(t, cid, f'{n}@x.test', n.title())
        ch.submit_challenge_response(t, cid, f'{n}@x.test', n.title(), f'{n} answer')
    if hours_after_expiry is not None:  # move the answer window so it ended this many hours ago
        end = (datetime.now(timezone.utc) - timedelta(hours=hours_after_expiry)).isoformat(timespec='seconds')
        _db(t).execute(f"UPDATE {_p(t)}_challenges SET expires_at = ? WHERE id = ?", (end, cid)); _db(t).commit()
    return cid


def _vote(t, cid, voter, for_name):
    rid = [r['id'] for r in ch.get_challenge_responses(t, cid) if r['student_name'] == for_name][0]
    ch.rate_challenge_response(t, cid, voter, rid, True)


def _points(t, name):
    return _db(t).execute(f"SELECT points FROM {_p(t)}_clients WHERE full_name = ?", (name,)).fetchone()['points']


def test_voting_stays_open_a_day_after_the_answer_window(tenant):
    cid = _setup(tenant, hours_after_expiry=2)           # answers closed 2 hours ago
    entry = challenge_feed(tenant, 'amy@x.test', ['c1'])[0]
    assert not entry['open'] and entry['voting_open'] and entry['voting_ends_at'] > entry['expires_at']
    assert ch.resolve_challenge_winner(tenant, cid) is None                  # not over yet
    assert len(entry['answers']) == 3                                         # everyone can read them now


def test_voting_ends_by_itself_a_day_after_and_most_votes_wins(tenant):
    cid = _setup(tenant, hours_after_expiry=25)
    _vote(tenant, cid, 'amy@x.test', 'Bob'); _vote(tenant, cid, 'cat@x.test', 'Bob'); _vote(tenant, cid, 'bob@x.test', 'Cat')
    res = ch.resolve_challenge_winner(tenant, cid)
    assert res['winner_name'] == 'Bob' and [w['email'] for w in res['winners']] == ['bob@x.test']
    assert _points(tenant, 'Bob') == 20 and _points(tenant, 'Cat') == 0


def test_a_tie_means_everyone_tied_wins_and_gets_the_points(tenant):
    cid = _setup(tenant)
    _vote(tenant, cid, 'amy@x.test', 'Bob'); _vote(tenant, cid, 'bob@x.test', 'Cat')
    res = ch.resolve_challenge_winner(tenant, cid, force=True)     # a teacher closes voting
    assert {w['email'] for w in res['winners']} == {'bob@x.test', 'cat@x.test'}
    assert _points(tenant, 'Bob') == 20 and _points(tenant, 'Cat') == 20 and _points(tenant, 'Amy') == 0
    entry = challenge_feed(tenant, 'amy@x.test', ['c1'])[0]
    assert {a['name'] for a in entry['answers'] if a['winner']} == {'Bob', 'Cat'} and not entry['voting_open']


def test_no_votes_means_no_winner_and_no_points(tenant):
    cid = _setup(tenant)
    assert ch.resolve_challenge_winner(tenant, cid, force=True) is None
    assert all(_points(tenant, n) == 0 for n in ('Amy', 'Bob', 'Cat'))


def test_a_vote_can_be_changed_until_voting_closes(tenant):
    cid = _setup(tenant)
    _vote(tenant, cid, 'amy@x.test', 'Bob'); _vote(tenant, cid, 'amy@x.test', 'Cat')
    counts = {r['student_name']: r['favorite_count'] for r in ch.get_challenge_responses(tenant, cid)}
    assert counts == {'Amy': 0, 'Bob': 0, 'Cat': 1}


def test_deadline_is_a_day_after_the_answer_window():
    assert voting_deadline('2026-11-09T10:00:00+00:00') == '2026-11-10T10:00:00+00:00'


HOST = {'Host': 'testschool.localhost'}


def test_the_rate_route_refuses_votes_once_voting_is_closed(client, vessel_owner, provisioned_vessel, flask_app, monkeypatch):
    from vessel_engine.modules import _registry
    monkeypatch.setattr(_registry, 'feature_enabled', lambda tenant, feature_id: True)
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    if client.get('/api/challenge/feed', headers=HOST).status_code == 404:
        pytest.skip('challenges module is not enabled for the test vessel')
    t, _ = provisioned_vessel
    with flask_app.app_context():
        _ensure_challenge_schema(t)
        ch.post_challenge(t, 'Q?', 'Q?', 'teach@x.test', 'Teach', 20, 48, '')
        cid = _db(t).execute(f"SELECT id FROM {_p(t)}_challenges").fetchone()['id']
        ch.accept_challenge(t, cid, 'amy@x.test', 'Amy'); ch.submit_challenge_response(t, cid, 'amy@x.test', 'Amy', 'a')
        rid = ch.get_challenge_responses(t, cid)[0]['id']
    open_vote = client.post('/api/challenge/rate', json={'challenge_id': cid, 'response_id': rid, 'is_favorite': True}, headers=HOST)
    assert open_vote.status_code == 200 and open_vote.get_json()['ok']      # a teacher/owner votes like anyone
    assert client.post('/api/challenge/close/' + cid, json={}, headers=HOST).status_code == 200
    closed = client.post('/api/challenge/rate', json={'challenge_id': cid, 'response_id': rid, 'is_favorite': False}, headers=HOST)
    assert closed.status_code == 403
