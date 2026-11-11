"""Class summary modal endpoint: info, session, attendees (sign-ups vs enrolled), authz."""
import pytest

HOST = {'Host': 'testschool.localhost'}
DAY = '2026-11-12'


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


@pytest.fixture()
def setup(provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client
    from vessel_engine.modules.class_tracker.db import get_or_create_session, _db, _p
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Summary Lab', schedule_day='Thursday', schedule_time='19:30')
        get_or_create_session(t, cid, '2026-11-12')  # a real session, so notes/attendance are accepted
        mid = create_client(t, full_name='Aya Sato', email='aya.s@test.local')
        _ensure_class_tracker_schema(t)
    return {'class_id': cid, 'member': mid}


def _get(c, cid, date=DAY):
    return c.get(f'/api/class/{cid}/summary?date={date}', headers=HOST)


def test_summary_signups_matched_and_unmatched(owner_client, setup):
    owner_client.post('/api/backstage/rsvp-import', headers=HOST,
                      json={'class_id': setup['class_id'], 'date': DAY, 'csv': 'Name\nAya Sato\nNick Name\n'})
    owner_client.post('/api/attendance', headers=HOST, json={'student_id': setup['member'],
                      'class_id': setup['class_id'], 'status': 'present', 'date': DAY})
    data = _get(owner_client, setup['class_id']).get_json()
    assert data['ok'] and data['class']['name'] == 'Summary Lab' and data['attendee_source'] == 'signups'
    by_name = {a['name']: a for a in data['attendees']}
    assert by_name['Aya Sato']['matched'] and by_name['Aya Sato']['status'] == 'present'
    assert by_name['Nick Name']['matched'] is False
    assert data['notes_url'].startswith('/ensemble-room?class_id=') and data['notes_url'].endswith('#class-notes')


def test_summary_falls_back_to_enrolled(owner_client, setup, flask_app, provisioned_vessel):
    from vessel_engine.db import _db, _p
    t = provisioned_vessel[0]
    with flask_app.app_context():
        _db(t).execute(f"INSERT INTO {_p(t)}_enrollments (id, client_id, class_id) VALUES ('e1', ?, ?)",
                       (setup['member'], setup['class_id']))
        _db(t).commit()
    data = _get(owner_client, setup['class_id']).get_json()
    assert data['attendee_source'] == 'enrolled' and [a['name'] for a in data['attendees']] == ['Aya Sato']


def test_summary_validation_and_missing(owner_client, setup):
    assert _get(owner_client, setup['class_id'], 'nope').status_code == 400
    assert _get(owner_client, 'ghost').status_code == 404
    assert _get(owner_client, setup['class_id'], '').get_json()['session'] is None


def test_summary_requires_login(client, setup):
    assert client.get(f"/api/class/{setup['class_id']}/summary", headers=HOST).status_code in (401, 302, 403)


def test_summary_counts_guests_in_headcount(owner_client, setup):
    owner_client.post('/api/backstage/rsvp-import', headers=HOST,
                      json={'class_id': setup['class_id'], 'date': DAY, 'csv': 'Name,Guests\nAya Sato,1\nNick Name,\n'})
    data = _get(owner_client, setup['class_id']).get_json()
    by_name = {a['name']: a for a in data['attendees']}
    assert by_name['Aya Sato']['guests'] == 1 and by_name['Nick Name']['guests'] == 0
    assert data['headcount'] == 3
