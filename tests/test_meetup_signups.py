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
    assert r == {'added': 4, 'matched': 3, 'unmatched': 1}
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
