"""
Roll call must persist and be idempotent (user report 2026-11-09: "attendance records do not
persist, when I take roll call, the data is lost on refresh").

Root causes covered here:
  - ABSENT was never stored.
  - Every click inserted a duplicate row and awarded another point.
  - Nothing read the saved marks back (GET /api/attendance/day).
"""
import pytest

HOST = {'Host': 'testschool.localhost'}
DAY = '2026-11-10'


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


@pytest.fixture()
def roster(provisioned_vessel, flask_app):
    """A class with two students, created inside an app context (db helpers read flask.g)."""
    from vessel_engine.db import create_class, create_client
    from vessel_engine.modules.class_tracker.db import get_or_create_session
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(tenant, name='Roll Call Lab', schedule_day='Tuesday', schedule_time='19:30')
        get_or_create_session(tenant, cid, '2026-11-10')  # a real session, so notes/attendance are accepted
        get_or_create_session(tenant, cid, '2026-11-17')  # a real session, so notes/attendance are accepted
        a = create_client(tenant, full_name='Aya Sato', email='aya@test.local')
        b = create_client(tenant, full_name='Ben Ito', email='ben@test.local')
    return {'tenant': tenant, 'class_id': cid, 'a': a, 'b': b}


def _mark(c, r, who, status, date=DAY):
    return c.post('/api/attendance', headers=HOST,
                  json={'student_id': r[who], 'class_id': r['class_id'], 'status': status, 'date': date})


def _day(c, r, date=DAY):
    return c.get(f"/api/attendance/day?class_id={r['class_id']}&date={date}", headers=HOST).get_json()


def _count_rows(flask_app, r):
    from vessel_engine.db import _db, _p
    with flask_app.app_context():
        t = r['tenant']
        return _db(t).execute(f"SELECT COUNT(*) FROM {_p(t)}_attendance").fetchone()[0]


class TestRollCall:
    def test_all_three_statuses_persist_and_read_back(self, owner_client, roster):
        assert _mark(owner_client, roster, 'a', 'present').get_json()['ok'] is True
        assert _mark(owner_client, roster, 'b', 'absent').get_json()['ok'] is True
        got = _day(owner_client, roster)
        assert got['ok'] is True
        assert got['statuses'] == {roster['a']: 'present', roster['b']: 'absent'}  # absent survives

    def test_remarking_updates_instead_of_duplicating(self, owner_client, roster, flask_app):
        for status in ('present', 'present', 'late', 'absent', 'late'):
            assert _mark(owner_client, roster, 'a', status).status_code == 200
        assert _count_rows(flask_app, roster) == 1
        assert _day(owner_client, roster)['statuses'][roster['a']] == 'late'

    def test_points_awarded_once_and_removed_on_absent(self, owner_client, roster):
        first = _mark(owner_client, roster, 'a', 'present').get_json()
        again = _mark(owner_client, roster, 'a', 'late').get_json()
        assert (first['points_delta'], again['points_delta']) == (1, 0)
        assert again['new_balance'] == first['new_balance']
        gone = _mark(owner_client, roster, 'a', 'absent').get_json()
        assert gone['points_delta'] == -1 and gone['new_balance'] == first['new_balance'] - 1
        back = _mark(owner_client, roster, 'a', 'present').get_json()
        assert back['points_delta'] == 1

    def test_days_are_independent(self, owner_client, roster):
        _mark(owner_client, roster, 'a', 'present', date='2026-11-10')
        _mark(owner_client, roster, 'a', 'absent', date='2026-11-17')
        assert _day(owner_client, roster, '2026-11-10')['statuses'][roster['a']] == 'present'
        assert _day(owner_client, roster, '2026-11-17')['statuses'][roster['a']] == 'absent'
        assert _day(owner_client, roster, '2026-11-24')['statuses'] == {}

    def test_validation(self, owner_client, roster):
        assert _mark(owner_client, roster, 'a', 'napping').status_code == 400
        assert _mark(owner_client, roster, 'a', 'present', date='not-a-date').status_code == 400
        assert owner_client.post('/api/attendance', headers=HOST, json={'status': 'present'}).status_code == 400
        assert owner_client.get('/api/attendance/day', headers=HOST).status_code == 400


class TestAttendanceStateDirect:
    def test_set_attendance_rejects_unknown_status(self, roster, flask_app):
        from vessel_engine.db.attendance_state import set_attendance
        with flask_app.app_context():
            with pytest.raises(ValueError):
                set_attendance(roster['tenant'], roster['a'], roster['class_id'], 'maybe', DAY)

    def test_points_never_go_below_zero(self, roster, flask_app):
        from vessel_engine.db import _db, _p
        from vessel_engine.db.attendance_state import set_attendance
        t = roster['tenant']
        with flask_app.app_context():
            set_attendance(t, roster['a'], roster['class_id'], 'present', DAY)
            _db(t).execute(f"UPDATE {_p(t)}_clients SET points = 0 WHERE id = ?", (roster['a'],))
            _db(t).commit()
            out = set_attendance(t, roster['a'], roster['class_id'], 'absent', DAY)
            pts = _db(t).execute(f"SELECT points FROM {_p(t)}_clients WHERE id = ?", (roster['a'],)).fetchone()[0]
        assert out['points_delta'] == -1 and pts == 0
