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


WORDS = ("YES AND", "CALLBACK", "FREEZE TAG", "SPOTLIGHT", "ENCORE")


def _ship_words(tenant, words=WORDS):
    """Write the vessel's word file where `svc.vessel_words` looks for it (the words belong to the vessel)."""
    import json
    import os
    from flask import current_app
    folder = os.path.join(current_app.root_path, current_app.config.get("INSTANCES_DIR", "instances"),
                          tenant.get("vessel_slug") or tenant.get("slug"))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "checkin_words.json"), "w", encoding="utf-8") as fh:
        json.dump({"words": list(words)}, fh)


def test_vessel_without_a_word_list_gets_4_digits(world):
    tenant, class_id, *_ = world
    c = code(tenant, class_id)
    assert len(c) == 4 and c.isdigit() and code(tenant, class_id) == c


def test_code_is_a_word_from_the_vessel_list_and_stable_all_day(world):
    tenant, class_id, *_ = world
    _ship_words(tenant)
    c = code(tenant, class_id)
    assert c in WORDS and code(tenant, class_id) == c


def test_typed_word_ignores_case_spaces_and_hyphens(world):
    tenant, class_id, student, _ = world
    from vessel_engine.modules.self_checkin import db as cdb
    cdb.put_code(tenant, class_id, DAY, "YES AND")
    s = student()
    assert svc.check_in(tenant, s, class_id, "  yes-and ", now=at(19, 20))["class_id"] == class_id
    assert svc.normalize("Yes And!") == svc.normalize("yesand") == "YESAND"


def _seed_used(tenant, words, day):
    from vessel_engine.db import _db, _p
    db = _db(tenant)
    for i, w in enumerate(words):
        db.execute(f"INSERT INTO {_p(tenant)}_checkin_codes (class_id, session_date, code) VALUES (?, ?, ?)",
                   (f"old-{i}", day, w))
    db.commit()


def test_a_word_is_not_reused_within_six_months_school_wide(world):
    tenant, class_id, *_ = world
    _ship_words(tenant)
    _seed_used(tenant, WORDS[1:], "2026-06-01")          # 162 days before DAY: every word but the first is taken
    assert code(tenant, class_id) == WORDS[0]


def test_a_word_comes_back_after_six_months(world):
    tenant, class_id, *_ = world
    _ship_words(tenant)
    _seed_used(tenant, WORDS[1:], "2026-05-01")          # 193 days before DAY: all free again
    _seed_used(tenant, [WORDS[0]], "2026-11-03")         # ...except the first, used last week
    assert code(tenant, class_id) != WORDS[0]


def test_when_every_word_was_used_recently_the_oldest_comes_back(world):
    tenant, class_id, *_ = world
    _ship_words(tenant)
    _seed_used(tenant, WORDS[:-1], "2026-11-01")
    _seed_used(tenant, [WORDS[-1]], "2026-09-01")
    assert code(tenant, class_id) == WORDS[-1]


@pytest.mark.parametrize("hh,mm,state", [(18, 29, "later"), (18, 30, "staff_only"), (19, 14, "staff_only"),
                                         (19, 15, "open"), (21, 45, "open"), (21, 46, None)])
def test_staff_see_the_code_from_an_hour_before_until_check_in_closes(world, hh, mm, state):
    tenant, class_id, *_ = world
    rows = svc.staff_codes(tenant, lambda c: True, lambda c: False, now=at(hh, mm))
    if state is None:
        assert rows == []
        return
    (row,) = rows
    assert row["state"] == state and row["shows_at"].startswith("2026-11-10T18:30")
    assert (row["code"] is None) == (state == "later")
    if row["code"]:
        assert row["code"] == code(tenant, class_id)


def test_staff_codes_filter_by_visibility_and_list_own_classes_first(world):
    from vessel_engine.db import create_class
    tenant, class_id, *_ = world
    other = create_class(tenant, name="Tuesday Short Form", schedule_day="Tuesday", schedule_time="19:00")
    rows = svc.staff_codes(tenant, lambda c: True, lambda c: c["id"] == class_id, now=at(18, 45))
    assert [(r["class_id"], r["mine"]) for r in rows] == [(class_id, True), (other, False)]
    assert rows[0]["code"] != rows[1]["code"]
    assert svc.staff_codes(tenant, lambda c: c["id"] == other, lambda c: False, now=at(18, 45))[0]["class_id"] == other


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
    assert {"/api/my/checkin", "/api/class/<class_id>/checkin-code", "/api/attendance-sheet/self",
            "/api/checkin-codes/today"} <= rules
