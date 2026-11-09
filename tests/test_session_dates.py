"""Notes and attendance only accept a real, non-cancelled session of the class."""
from datetime import date, timedelta

import pytest

from vessel_engine.db import _db, _p


def is_real_session(*a):
    from vessel_engine.modules.class_tracker.session_dates import is_real_session as f  # lazy: avoids a circular import at collection
    return f(*a)


def _last(weekday_name: str, days_back: int = 0) -> date:
    """Most recent past date (not today) falling on the given weekday."""
    d = date.today() - timedelta(days=1 + days_back)
    while d.strftime('%A') != weekday_name:
        d -= timedelta(days=1)
    return d


@pytest.fixture()
def tenant(provisioned_vessel, flask_app):
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
    t, _ = provisioned_vessel
    ctx = flask_app.app_context(); ctx.push()
    _ensure_class_tracker_schema(t)
    p, d = _p(t), _db(t)
    d.execute(f"INSERT INTO {p}_classes (id, name, schedule_day) VALUES ('sat', 'Saturday Class', 'Saturday')")
    d.commit()
    yield t
    ctx.pop()


def _session(t, day, status='scheduled'):
    p, d = _p(t), _db(t)
    d.execute(f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status) VALUES (?,?,?,?)",
              (f'sess-{day}', 'sat', day, status))
    d.commit()


def test_a_monday_is_not_a_session_of_a_saturday_class(tenant):
    monday = _last('Monday')
    assert not is_real_session(tenant, 'sat', monday.isoformat())


def test_last_saturday_counts_by_the_weekly_pattern_but_a_future_one_does_not(tenant):
    assert is_real_session(tenant, 'sat', _last('Saturday').isoformat())
    future = date.today() + timedelta(days=14)
    while future.strftime('%A') != 'Saturday':
        future += timedelta(days=1)
    assert not is_real_session(tenant, 'sat', future.isoformat())


def test_explicit_rows_decide_and_cancelled_ones_do_not_count(tenant):
    sat = _last('Saturday')
    _session(tenant, sat.isoformat(), 'cancelled')
    assert not is_real_session(tenant, 'sat', sat.isoformat())
    other = (sat - timedelta(days=7)).isoformat()
    _session(tenant, other)
    assert is_real_session(tenant, 'sat', other)


def test_bad_dates_and_unknown_classes_are_rejected(tenant):
    assert not is_real_session(tenant, 'sat', 'not-a-date')
    assert not is_real_session(tenant, 'nope', _last('Saturday').isoformat())


HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner, provisioned_vessel):
    _, _, temp_pw = vessel_owner
    client.post('/login', data={'email': 'owner@testschool.local', 'password': temp_pw}, headers=HOST)
    return client


def test_routes_refuse_a_monday_for_a_saturday_class_and_create_no_session(owner_client, provisioned_vessel, flask_app, monkeypatch):
    from vessel_engine.modules import _registry
    monkeypatch.setattr(_registry, 'feature_enabled', lambda tenant, feature_id: True)
    from vessel_engine.db import create_class, create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(tenant, name='Saturday Class', schedule_day='Saturday', schedule_time='18:00')
        sid = create_client(tenant, full_name='Aya Sato', email='aya.sd@test.local')
    monday = _last('Monday').isoformat()
    note = owner_client.post('/api/class-tracker/session-note', headers=HOST,
                             json={'class_id': cid, 'session_date': monday, 'went_well': 'x'})
    att = owner_client.post('/api/attendance', headers=HOST,
                            json={'student_id': sid, 'class_id': cid, 'status': 'present', 'date': monday})
    snote = owner_client.post('/api/class-tracker/student-note', headers=HOST,
                              json={'class_id': cid, 'student_id': sid, 'session_date': monday, 'note_text': 'x'})
    assert (note.status_code, att.status_code, snote.status_code) == (400, 400, 400)
    with flask_app.app_context():
        p, d = _p(tenant), _db(tenant)
        assert d.execute(f"SELECT COUNT(*) FROM {p}_class_sessions WHERE session_date = ?", (monday,)).fetchone()[0] == 0
    saturday = _last('Saturday').isoformat()
    ok = owner_client.post('/api/attendance', headers=HOST,
                           json={'student_id': sid, 'class_id': cid, 'status': 'present', 'date': saturday})
    assert ok.status_code == 200
