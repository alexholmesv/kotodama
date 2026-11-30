"""Self check-in (18.7) + Front Row (18.8): window, code, walk-ins, once only, override, lockout, first wins."""
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import vessel_engine.modules._registry as registry
from vessel_engine.modules.self_checkin import service as svc

TZ = ZoneInfo("Asia/Tokyo")
DAY = "2026-11-10"                                   # a Tuesday in the past, so it is a real session of a Tuesday class


def at(hh, mm):
    return datetime(2026, 11, 10, hh, mm, tzinfo=TZ)


@pytest.fixture()
def world(provisioned_vessel, flask_app, monkeypatch):
    from vessel_engine.db import _db, _p, create_class, create_client
    from vessel_engine.db.meetup_attendees import _enroll
    tenant = provisioned_vessel[0]
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f in ("self_checkin", "trophy_scheme"))
    with flask_app.app_context():
        from vessel_engine.modules.challenges import run_migrations
        run_migrations(tenant)
        from vessel_engine.modules.showcases.showcase_db import ensure_showcase_schema
        ensure_showcase_schema(tenant)
        from vessel_engine.modules.trophy_scheme.db import ensure_baseline
        ensure_baseline(tenant)
        from vessel_engine.modules.self_checkin import run_migrations as sc_migrate
        sc_migrate(tenant)
        class_id = create_class(tenant, name="Tuesday Long Form", schedule_day="Tuesday", schedule_time="19:30")

        def student(enrolled=True):
            cid = create_client(tenant, full_name="S " + uuid.uuid4().hex[:4], email=f"{uuid.uuid4().hex[:8]}@test.local")
            if enrolled:
                _enroll(_db(tenant), _p(tenant), cid, class_id)
                _db(tenant).commit()
            return cid

        def points(cid):
            return _db(tenant).execute(f"SELECT points FROM {_p(tenant)}_clients WHERE id = ?", (cid,)).fetchone()[0] or 0

        yield tenant, class_id, student, points


def code(tenant, class_id):
    return svc.get_or_create_code(tenant, class_id, DAY)


def test_window_is_15_min_before_start_to_15_after_a_two_hour_class():
    opens, closes = svc.window("19:30", DAY)
    assert (opens.hour, opens.minute) == (19, 15) and (closes.hour, closes.minute) == (21, 45)
    assert svc.window("", DAY) is None and svc.window("later", DAY) is None


def test_code_is_four_digits_and_stable_all_day(world):
    tenant, class_id, *_ = world
    c = code(tenant, class_id)
    assert len(c) == 4 and c.isdigit() and code(tenant, class_id) == c


def test_check_in_marks_present_with_the_usual_point_and_flags_it(world):
    from vessel_engine.db.attendance_state import get_attendance_for_day
    from vessel_engine.modules.self_checkin import db as cdb
    tenant, class_id, student, points = world
    s = student()
    res = svc.check_in(tenant, s, class_id, code(tenant, class_id), ip="203.0.113.7", now=at(19, 20))
    assert res["points_delta"] == 1 and points(s) >= 1
    assert get_attendance_for_day(tenant, class_id, DAY)[s] == "present"
    rows = cdb.self_checkins_for(tenant, class_id, DAY)
    assert [(r["client_id"], r["ip"]) for r in rows] == [(s, "203.0.113.7")]


@pytest.mark.parametrize("hh,mm,expected", [(19, 14, svc.TOO_EARLY), (19, 15, None), (21, 45, None), (21, 46, svc.TOO_LATE)])
def test_window_edges(world, hh, mm, expected):
    tenant, class_id, student, _ = world
    s = student()
    if expected:
        with pytest.raises(svc.CheckInError) as e:
            svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(hh, mm))
        assert e.value.code == expected
    else:
        assert svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(hh, mm))["class_id"] == class_id


def test_walk_in_counts_for_that_session_only(world):
    from vessel_engine.db import _db, _p
    from vessel_engine.db.attendance_history import sessions_attended
    from vessel_engine.db.attendance_state import get_attendance_for_day
    tenant, class_id, student, points = world
    s = student(enrolled=False)
    res = svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(19, 30))
    assert res["points_delta"] == 1 and get_attendance_for_day(tenant, class_id, DAY)[s] == "present"
    assert sessions_attended(tenant, s) == 1
    enrolled = _db(tenant).execute(f"SELECT COUNT(*) FROM {_p(tenant)}_enrollments WHERE client_id = ?", (s,)).fetchone()[0]
    assert enrolled == 0


def test_walk_in_never_takes_front_row(world):
    from vessel_engine.modules.trophy_scheme import exclusive as ex
    tenant, class_id, student, _ = world
    walker, regular = student(enrolled=False), student()
    first = svc.check_in(tenant, walker, class_id, code(tenant, class_id), now=at(19, 20))
    second = svc.check_in(tenant, regular, class_id, code(tenant, class_id), now=at(19, 25))
    assert first["front_row"] is False and second["front_row"] is True
    assert not ex.counts_for(tenant, walker)


def test_a_test_account_checking_in_first_does_not_block_front_row(world, monkeypatch):
    from vessel_engine.db import _db, _p
    tenant, class_id, student, _ = world
    tester, regular = student(), student()
    email = _db(tenant).execute(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (tester,)).fetchone()[0]
    monkeypatch.setenv("TEST_ACCOUNT_EMAILS", email)
    assert svc.check_in(tenant, tester, class_id, code(tenant, class_id), now=at(19, 20))["front_row"] is False
    assert svc.check_in(tenant, regular, class_id, code(tenant, class_id), now=at(19, 25))["front_row"] is True


def test_walk_in_still_needs_the_right_code(world):
    tenant, class_id, student, _ = world
    real = code(tenant, class_id)
    with pytest.raises(svc.CheckInError) as e:
        svc.check_in(tenant, student(enrolled=False), class_id, "0000" if real != "0000" else "1111", now=at(19, 30))
    assert e.value.code == svc.WRONG_CODE


def test_stopped_class_and_unknown_student_are_refused(world):
    from vessel_engine.db import _db, _p
    tenant, class_id, student, _ = world
    s, secret = student(enrolled=False), code(tenant, class_id)
    with pytest.raises(svc.CheckInError) as e:
        svc.check_in(tenant, "nobody", class_id, secret, now=at(19, 30))
    assert e.value.code == svc.NOT_AVAILABLE
    _db(tenant).execute(f"UPDATE {_p(tenant)}_classes SET is_active = 0 WHERE id = ?", (class_id,))
    _db(tenant).commit()
    with pytest.raises(svc.CheckInError) as e:
        svc.check_in(tenant, s, class_id, secret, now=at(19, 30))
    assert e.value.code == svc.NOT_AVAILABLE
    assert svc.open_classes(tenant, s, now=at(19, 30)) == []


def test_wrong_weekday_has_no_session(world):
    tenant, class_id, student, _ = world
    with pytest.raises(svc.CheckInError) as e:       # Wednesday 11 Nov: a Tuesday class has no session
        svc.check_in(tenant, student(), class_id, "0000", now=datetime(2026, 11, 11, 19, 30, tzinfo=TZ))
    assert e.value.code == svc.NO_SESSION


def test_only_once_and_teacher_absent_mark_is_respected(world):
    from vessel_engine.db.attendance_state import set_attendance
    tenant, class_id, student, _ = world
    a, b = student(), student()
    svc.check_in(tenant, a, class_id, code(tenant, class_id), now=at(19, 30))
    with pytest.raises(svc.CheckInError) as e:
        svc.check_in(tenant, a, class_id, code(tenant, class_id), now=at(19, 31))
    assert e.value.code == svc.ALREADY
    set_attendance(tenant, b, class_id, "absent", DAY)
    with pytest.raises(svc.CheckInError) as e:
        svc.check_in(tenant, b, class_id, code(tenant, class_id), now=at(19, 31))
    assert e.value.code == svc.MARKED_ABSENT


def test_teacher_can_override_a_self_check_in(world):
    from vessel_engine.db.attendance_state import get_attendance_for_day, set_attendance
    tenant, class_id, student, _ = world
    s = student()
    svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(19, 30))
    set_attendance(tenant, s, class_id, "absent", DAY)
    assert get_attendance_for_day(tenant, class_id, DAY)[s] == "absent"


def test_wrong_codes_lock_the_student_out_after_five(world):
    tenant, class_id, student, _ = world
    s = student()
    real = code(tenant, class_id)
    wrong = "0000" if real != "0000" else "1111"
    for left in (4, 3, 2, 1, 0):
        with pytest.raises(svc.CheckInError) as e:
            svc.check_in(tenant, s, class_id, wrong, now=at(19, 30))
        assert e.value.code == svc.WRONG_CODE and e.value.extra["tries_left"] == left
    with pytest.raises(svc.CheckInError) as e:       # even the right code is refused now
        svc.check_in(tenant, s, class_id, real, now=at(19, 30))
    assert e.value.code == svc.LOCKED


def test_open_classes_lists_only_what_is_open_now(world):
    tenant, class_id, student, _ = world
    s = student()
    assert svc.open_classes(tenant, s, now=at(18, 0)) == []
    assert [c["class_id"] for c in svc.open_classes(tenant, s, now=at(19, 20))] == [class_id]
    assert [c["walk_in"] for c in svc.open_classes(tenant, s, now=at(19, 20))] == [False]
    assert [(c["class_id"], c["walk_in"]) for c in svc.open_classes(tenant, student(enrolled=False), now=at(19, 20))] == [(class_id, True)]


def test_front_row_goes_to_the_first_self_check_in_only(world):
    from vessel_engine.modules.trophy_scheme import exclusive as ex
    tenant, class_id, student, _ = world
    first, second = student(), student()
    r1 = svc.check_in(tenant, first, class_id, code(tenant, class_id), now=at(19, 20))
    r2 = svc.check_in(tenant, second, class_id, code(tenant, class_id), now=at(19, 25))
    assert r1["front_row"] is True and r2["front_row"] is False
    assert ex.counts_for(tenant, first).get("front_row") == 1 and not ex.counts_for(tenant, second).get("front_row")


def test_front_row_is_per_session_so_next_week_is_open_again(world):
    from vessel_engine.modules.trophy_scheme import exclusive as ex
    tenant, class_id, student, _ = world
    s = student()
    svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(19, 20))
    won = ex.award_exclusive(tenant, "front_row", f"{class_id}:2026-11-17", s, "next week")
    assert won and ex.counts_for(tenant, s)["front_row"] == 2


def test_module_off_means_no_front_row_but_check_in_still_works(world, monkeypatch):
    from vessel_engine.modules.trophy_scheme import exclusive as ex
    tenant, class_id, student, _ = world
    monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "self_checkin")
    s = student()
    assert svc.check_in(tenant, s, class_id, code(tenant, class_id), now=at(19, 20))["front_row"] is False
    assert not ex.counts_for(tenant, s)


def test_routes_are_registered(flask_app):
    rules = {r.rule for r in flask_app.url_map.iter_rules()}
    assert {"/api/my/checkin", "/api/class/<class_id>/checkin-code", "/api/attendance-sheet/self"} <= rules
