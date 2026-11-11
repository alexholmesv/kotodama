"""Meetup sign-up matching: alias/name match, review queue, linking, CSV import, routes."""
import sqlite3

import pytest

from vessel_engine.db import meetup_attendees as ma

HOST = {'Host': 'testschool.localhost'}
P = 'x'


@pytest.fixture()
def db():
    d = sqlite3.connect(':memory:')
    d.execute(f"CREATE TABLE {P}_clients (id TEXT PRIMARY KEY, full_name TEXT, is_active INT DEFAULT 1, deleted_at TEXT)")
    d.execute(f"CREATE TABLE {P}_classes (id TEXT PRIMARY KEY, name TEXT)")
    d.execute(f"CREATE TABLE {P}_enrollments (id TEXT PRIMARY KEY, client_id TEXT, class_id TEXT, enrolled_at TEXT)")
    d.executemany(f"INSERT INTO {P}_clients (id, full_name) VALUES (?, ?)",
                  [('c1', 'Aya Sato'), ('c2', 'José Núñez'), ('c3', 'Ben Ito')])
    d.execute(f"INSERT INTO {P}_classes VALUES ('k1', 'Foundations')")
    ma.ensure_schema(d, P)
    return d


def test_norm_ignores_case_accents_punctuation():
    assert ma.norm('  JOSÉ   núñez!! ') == ma.norm('Jose Nunez') == 'jose nunez'


def test_full_name_matches_and_enrolls_alias_wins_and_rest_unmatched(db):
    db.execute(f"UPDATE {P}_clients SET meetup_name = 'sushi_ben' WHERE id = 'c3'")
    r = ma.record_attendees(db, P, 'k1', '2026-11-12', ['aya sato', 'Jose Nunez', 'Sushi Ben', 'Mystery Handle'])
    assert r == {'added': 4, 'matched': 3, 'unmatched': 1, 'removed': 0}
    enrolled = {x[0] for x in db.execute(f"SELECT client_id FROM {P}_enrollments")}
    assert enrolled == {'c1', 'c2', 'c3'}
    assert [u['meetup_name'] for u in ma.get_unmatched(db, P)] == ['Mystery Handle']


def test_resync_is_idempotent_and_keeps_manual_links(db):
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Mystery Handle'])
    att = ma.get_unmatched(db, P)[0]
    assert ma.link_attendee(db, P, att['id'], 'c1') is True
    again = ma.record_attendees(db, P, 'k1', '2026-11-12', ['Mystery Handle'])
    assert again['added'] == 0 and again['matched'] == 1
    assert db.execute(f"SELECT COUNT(*) FROM {P}_session_attendees").fetchone()[0] == 1
    assert db.execute(f"SELECT COUNT(*) FROM {P}_enrollments").fetchone()[0] == 1


def test_link_remembers_alias_for_other_sessions(db):
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Mystery Handle'])
    ma.record_attendees(db, P, 'k1', '2026-11-19', ['Mystery Handle'])
    att = ma.get_unmatched(db, P)[0]
    ma.link_attendee(db, P, att['id'], 'c2')
    assert ma.get_unmatched(db, P) == []  # both dates linked
    assert db.execute(f"SELECT meetup_name FROM {P}_clients WHERE id='c2'").fetchone()[0] == 'Mystery Handle'
    later = ma.record_attendees(db, P, 'k1', '2026-11-26', ['mystery handle'])
    assert later['matched'] == 1  # alias now matches automatically


def test_link_rejects_unknown(db):
    assert ma.link_attendee(db, P, 'nope', 'c1') is False
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Zed'])
    assert ma.link_attendee(db, P, ma.get_unmatched(db, P)[0]['id'], 'ghost') is False


def test_deleted_member_is_not_matched(db):
    db.execute(f"UPDATE {P}_clients SET deleted_at = 'x' WHERE id = 'c1'")
    assert ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato'])['unmatched'] == 1


def test_csv_parsing():
    assert ma.names_from_csv('﻿Name,Email\nAya Sato,a@x\n,b@x\nBen,c@x\n') == ['Aya Sato', 'Ben']
    assert ma.names_from_csv('Aya\nBen\n') == ['Aya', 'Ben']
    assert ma.names_from_csv('') == []


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


def test_routes_import_review_link(owner_client, provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Route Lab', schedule_day='Monday', schedule_time='19:00')
        mid = create_client(t, full_name='Aya Sato', email='aya.m@test.local')
    r = owner_client.post('/api/backstage/rsvp-import', headers=HOST,
                          json={'class_id': cid, 'date': '2026-11-12', 'csv': 'Name\nAya Sato\nNick Name\n'}).get_json()
    assert (r['ok'], r['matched'], r['unmatched']) == (True, 1, 1)
    rev = owner_client.get('/api/backstage/rsvp-review', headers=HOST).get_json()
    assert [u['meetup_name'] for u in rev['unmatched']] == ['Nick Name']
    assert any(m['id'] == mid for m in rev['members'])
    assert owner_client.post('/api/backstage/rsvp-link', headers=HOST,
                             json={'attendee_id': rev['unmatched'][0]['id'], 'client_id': mid}).get_json()['ok'] is True
    assert owner_client.get('/api/backstage/rsvp-review', headers=HOST).get_json()['unmatched'] == []
    assert owner_client.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid}).status_code == 400
    assert owner_client.post('/api/person/meetup-name', headers=HOST,
                             json={'person_id': mid, 'meetup_name': 'ayaya'}).get_json()['ok'] is True


def test_unlink_sends_alias_signups_back_and_relink_restores(db):
    db.execute(f"UPDATE {P}_clients SET meetup_name = 'sushi_ben' WHERE id = 'c3'")
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['sushi_ben', 'Aya Sato'])
    assert ma.get_unmatched(db, P) == []
    r = ma.set_alias(db, P, 'c3', '')                       # unlink Ben
    assert r['detached'] == 1
    assert [u['meetup_name'] for u in ma.get_unmatched(db, P)] == ['sushi_ben']
    assert db.execute(f"SELECT meetup_name FROM {P}_clients WHERE id='c3'").fetchone()[0] is None
    # Aya was matched by her real name, so unlinking never touches her
    assert ma.set_alias(db, P, 'c1', '')['detached'] == 0
    assert db.execute(f"SELECT COUNT(*) FROM {P}_session_attendees WHERE client_id='c1'").fetchone()[0] == 1
    r = ma.set_alias(db, P, 'c3', 'Sushi Ben!')             # link again (different punctuation)
    assert r['matched'] == 1 and ma.get_unmatched(db, P) == []


def test_changing_alias_rematches(db):
    db.execute(f"UPDATE {P}_clients SET meetup_name = 'old_handle' WHERE id = 'c2'")
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['old_handle', 'new_handle'])
    r = ma.set_alias(db, P, 'c2', 'new_handle')
    assert (r['detached'], r['matched']) == (1, 1)
    assert [u['meetup_name'] for u in ma.get_unmatched(db, P)] == ['old_handle']


def test_alias_overview_and_routes(owner_client, provisioned_vessel, flask_app):
    from vessel_engine.db import create_client
    t = provisioned_vessel[0]
    with flask_app.app_context():
        mid = create_client(t, full_name='Kei Mori', email='kei.m@test.local')
    assert owner_client.post('/api/person/meetup-name', headers=HOST,
                             json={'person_id': mid, 'meetup_name': 'keimon'}).get_json()['ok'] is True
    people = owner_client.get('/api/backstage/meetup-aliases', headers=HOST).get_json()['people']
    assert {'id': mid, 'name': 'Kei Mori', 'alias': 'keimon', 'signups': 0} in people
    assert owner_client.post('/api/person/meetup-name', headers=HOST,
                             json={'person_id': mid, 'meetup_name': ''}).get_json()['ok'] is True
    people = owner_client.get('/api/backstage/meetup-aliases', headers=HOST).get_json()['people']
    assert next(p for p in people if p['id'] == mid)['alias'] is None
    assert owner_client.post('/api/person/meetup-name', headers=HOST,
                             json={'person_id': 'nope', 'meetup_name': 'x'}).status_code == 404


# --- guests + full-list mirroring ---------------------------------------------------------

def _guests(db, name_key):
    return db.execute(f"SELECT guests FROM {P}_session_attendees WHERE name_key = ?", (name_key,)).fetchone()[0]


def test_guests_are_stored_and_updated_on_resync(db):
    ma.record_attendees(db, P, 'k1', '2026-11-12', [{'name': 'Aya Sato', 'guests': 1}, 'Ben Ito'])
    assert _guests(db, 'aya sato') == 1 and _guests(db, 'ben ito') == 0
    ma.record_attendees(db, P, 'k1', '2026-11-12', [{'name': 'Aya Sato', 'guests': 2}])
    assert _guests(db, 'aya sato') == 2
    assert db.execute(f"SELECT COUNT(*) FROM {P}_session_attendees").fetchone()[0] == 2


def test_prune_removes_only_meetup_rows_missing_from_list(db):
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato', 'Ben Ito'])
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Walk In'], source='csv')
    r = ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato'], prune=True)
    assert r['removed'] == 1
    left = {x[0] for x in db.execute(f"SELECT name_key FROM {P}_session_attendees")}
    assert left == {'aya sato', 'walk in'}


def test_no_prune_by_default(db):
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato', 'Ben Ito'])
    assert ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato'])['removed'] == 0
    assert db.execute(f"SELECT COUNT(*) FROM {P}_session_attendees").fetchone()[0] == 2


def test_prune_is_scoped_to_one_session(db):
    ma.record_attendees(db, P, 'k1', '2026-11-19', ['Ben Ito'])
    ma.record_attendees(db, P, 'k1', '2026-11-12', ['Aya Sato'], prune=True)
    assert db.execute(f"SELECT COUNT(*) FROM {P}_session_attendees WHERE session_date = '2026-11-19'").fetchone()[0] == 1


def test_entries_from_csv_reads_guests_column():
    csv_text = "Name,Guests\nAya Sato,1\nBen Ito,\n"
    assert ma.entries_from_csv(csv_text) == [{'name': 'Aya Sato', 'guests': 1}, {'name': 'Ben Ito', 'guests': 0}]
    assert ma.names_from_csv(csv_text) == ['Aya Sato', 'Ben Ito']
