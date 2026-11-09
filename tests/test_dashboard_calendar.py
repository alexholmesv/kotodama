"""Teaching Dashboard calendar: the session query that feeds the week/month views."""
import pytest


def test_calendar_data_includes_classes_and_sessions(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p, create_class
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
    from vessel_engine.db.session_rsvps import get_calendar_sessions
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Cal Lab', schedule_day='Monday', schedule_time='19:00')
        _ensure_class_tracker_schema(t)
        db, p = _db(t), _p(t)
        db.execute(f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status) VALUES (?,?,?,?)",
                   ('s1', cid, '2026-11-16', 'cancelled'))
        db.commit()
        rows = get_calendar_sessions(t, '2026-11-01', '2026-11-30')
        empty = get_calendar_sessions(t, '2027-01-01', '2027-01-31')
    assert rows and rows[0]['date'] == '2026-11-16' and rows[0]['status'] == 'cancelled'
    assert empty == []


def test_sessions_by_class_groups_and_keeps_cancelled(provisioned_vessel, flask_app):
    from vessel_engine.db import _db, _p, create_class
    from vessel_engine.db.session_rsvps import get_sessions_by_class
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
    t = provisioned_vessel[0]
    with flask_app.app_context():
        cid = create_class(t, name='Group Lab', schedule_day='Saturday', schedule_time='18:00')
        _ensure_class_tracker_schema(t)
        db, p = _db(t), _p(t)
        have = {r['name'] for r in db.execute(f"PRAGMA table_info({p}_class_sessions)")}
        for col, typ in (('rsvp_count', 'INTEGER'), ('rsvp_limit', 'INTEGER'), ('synced_at', 'TEXT')):
            if col not in have:
                db.execute(f"ALTER TABLE {p}_class_sessions ADD COLUMN {col} {typ}")
        for i, (d, st) in enumerate([('2026-11-01', 'scheduled'), ('2026-11-14', 'cancelled'), ('2026-11-21', 'scheduled')]):
            db.execute(f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status) VALUES (?,?,?,?)",
                       (f'gs{i}', cid, d, st))
        db.commit()
        m = get_sessions_by_class(t, '2026-11-09')
    ds = [(s['date'], s['status'], s['upcoming']) for s in m[cid]]
    assert ds == [('2026-11-01', 'scheduled', False), ('2026-11-14', 'cancelled', True), ('2026-11-21', 'scheduled', True)]


def test_week_strip_flags_meetup_cancelled_session(provisioned_vessel, flask_app):
    """A class whose session this week is cancelled on Meetup is flagged, not shown as normal."""
    from datetime import date, timedelta
    from vessel_engine.context import _build_bigyes_context
    from vessel_engine.db import _db, _p, create_class
    from vessel_engine.modules.class_tracker.db import _ensure_class_tracker_schema
    t = provisioned_vessel[0]
    today = date.today()
    sat = today - timedelta(days=today.weekday()) + timedelta(days=5)
    with flask_app.test_request_context('/'):
        cid = create_class(t, name='Cancel Lab', schedule_day='Saturday', schedule_time='18:00')
        _ensure_class_tracker_schema(t)
        db, p = _db(t), _p(t)
        db.execute(f"INSERT INTO {p}_class_sessions (id, class_id, session_date, status) VALUES (?,?,?,?)",
                   ('wk1', cid, sat.isoformat(), 'cancelled'))
        db.commit()
        ctx = _build_bigyes_context(t)
    row = next(s for s in ctx['week_sessions'] if s['id'] == cid)
    assert row['cancelled'] is True
