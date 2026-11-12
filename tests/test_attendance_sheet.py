"""Attendance page: one row per class instance, per week; teachers scoped; bulk 'everyone present'."""
from datetime import date, timedelta

import pytest

HOST = {'Host': 'testschool.localhost'}
TODAY = date.today()
WEEKDAY = TODAY.strftime('%A')


@pytest.fixture()
def world(client, vessel_owner, provisioned_vessel, flask_app):
    from vessel_engine.db import create_class, create_client
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Roll Call Lab', schedule_day=WEEKDAY, schedule_time='19:30')
        other = create_class(t, name='Other Lab', schedule_day=(TODAY + timedelta(days=1)).strftime('%A'), schedule_time='18:00')
        ids = [create_client(t, full_name=n, email=f'{n[:3].lower()}@test.local') for n in ('Aya Sato', 'Ben Ito')]
    _, _, pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': pw}, headers=HOST)
    csv = 'Name,Guests\nAya Sato,1\nBen Ito,0\n'
    client.post('/api/backstage/rsvp-import', headers=HOST, json={'class_id': cid, 'date': TODAY.isoformat(), 'csv': csv})
    return client, cid, other, ids


def _week(c, start=''):
    return c.get(f'/api/attendance-sheet/week?start={start}', headers=HOST).get_json()


def test_week_lists_todays_instance_not_tomorrows_or_other_weeks(world):
    c, cid, other, ids = world
    w = _week(c)
    mine = [s for s in w['sessions'] if s['class_id'] == cid]
    assert [(s['date'], s['signed_up'], s['marked']) for s in mine] == [(TODAY.isoformat(), 2, 0)]
    assert all(s['class_id'] != other for s in w['sessions'] if s['date'] > TODAY.isoformat())   # future needs a stored row
    prev = _week(c, w['prev'])
    assert prev['week_start'] == w['prev'] and prev['next'] == w['week_start']


def test_past_weeks_list_every_instance_of_the_weekday_pattern(world):
    c, cid, _, _ = world
    prev = _week(c, _week(c)['prev'])
    assert [s['date'] for s in prev['sessions'] if s['class_id'] == cid] == [(TODAY - timedelta(days=7)).isoformat()]


def test_bulk_mark_everyone_present_updates_the_counts(world):
    c, cid, _, ids = world
    r = c.post('/api/attendance-sheet/bulk', headers=HOST, json={'class_id': cid, 'date': TODAY.isoformat(), 'student_ids': ids, 'status': 'present'}).get_json()
    assert r['ok'] and r['marked'] == 2
    mine = [s for s in _week(c)['sessions'] if s['class_id'] == cid][0]
    assert mine['marked'] == 2


def test_bulk_rejects_non_session_dates_and_bad_status(world):
    c, cid, _, ids = world
    wrong_day = (TODAY - timedelta(days=1)).isoformat()
    bad = c.post('/api/attendance-sheet/bulk', headers=HOST, json={'class_id': cid, 'date': wrong_day, 'student_ids': ids, 'status': 'present'})
    assert bad.status_code == 400
    assert c.post('/api/attendance-sheet/bulk', headers=HOST, json={'class_id': cid, 'date': TODAY.isoformat(), 'student_ids': ids, 'status': 'maybe'}).status_code == 400


def test_week_only_lists_classes_a_teacher_owns(flask_app, provisioned_vessel, world):
    from vessel_engine.db.attendance_week import monday_of, week_sessions
    _, cid, other, _ = world
    with flask_app.app_context():
        got = week_sessions(provisioned_vessel[0], monday_of(TODAY), only_class_ids={other}, today=TODAY)
    assert all(s['class_id'] == other for s in got)


def test_sidebar_has_attendance_under_ensemble_room_and_old_roll_call_is_replaced():
    from pathlib import Path
    t = Path(__file__).resolve().parent.parent / 'instances/improvazilla/templates'
    side = (t / 'partials/_sidebar.html').read_text()
    assert side.index("href=\"/ensemble-room\"") < side.index("href=\"/attendance\"")
    room = (t / 'ensemble_room.html').read_text()
    assert 'href="/attendance"' in room and 'im-att-class' not in room and '/api/attendance' not in room
    page = (t / 'attendance.html').read_text()
    assert all(u in page for u in ('/api/attendance-sheet/week', '/api/attendance-sheet/bulk', '/api/attendance'))


def test_no_weeks_after_the_current_one_and_future_days_cannot_be_marked(world):
    c, cid, _, ids = world
    this_week = _week(c)
    assert this_week['next'] is None
    beyond = _week(c, (TODAY + timedelta(days=21)).isoformat())          # asked for a future week -> clamped
    assert beyond['week_start'] == this_week['week_start'] and beyond['next'] is None
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    for url, body in (('/api/attendance-sheet/bulk', {'class_id': cid, 'date': tomorrow, 'student_ids': ids, 'status': 'present'}),
                      ('/api/attendance', {'class_id': cid, 'date': tomorrow, 'student_id': ids[0], 'status': 'present'})):
        r = c.post(url, headers=HOST, json=body)
        assert r.status_code == 400 and 'up to today' in r.get_json()['error']
    assert _week(c, this_week['prev'])['next'] == this_week['week_start']
