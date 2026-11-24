"""Showcase progress against a real vessel database (sessions + roll call + enrolment)."""
import uuid

import pytest

from vessel_engine.modules.showcases.db import create_unit
from vessel_engine.modules.showcases.progress import unit_progress, unit_session_dates

TODAY = "2026-02-10"
JANUARY_SATURDAYS = ["2026-01-03", "2026-01-10", "2026-01-17", "2026-01-24", "2026-01-31"]


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, class_id, January unit) for a Saturday class, inside an app context."""
    from vessel_engine.db import create_class
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
        unit = create_unit(tenant, class_id, "January", "2026-01-01", "2026-01-31")
        yield tenant, class_id, unit


def _student(tenant, name, class_id=None):
    from vessel_engine.db import _db, _p, create_client
    client_id = create_client(tenant, full_name=name, email=f"{uuid.uuid4().hex[:8]}@test.local")
    if class_id:
        _db(tenant).execute(f"INSERT INTO {_p(tenant)}_enrollments (id, client_id, class_id) VALUES (?, ?, ?)",
                            (str(uuid.uuid4()), client_id, class_id))
        _db(tenant).commit()
    return client_id


def _mark(tenant, client_id, class_id, status, day):
    from vessel_engine.db.attendance_state import set_attendance
    set_attendance(tenant, client_id, class_id, status, day)


def _row(progress, client_id):
    return next(s for s in progress["students"] if s["client_id"] == client_id)


class TestSessionDates:
    def test_weekly_pattern_fills_days_with_no_stored_row(self, world):
        tenant, _, unit = world
        assert unit_session_dates(tenant, unit, TODAY) == JANUARY_SATURDAYS

    def test_future_weekdays_are_projected_from_the_class_weekday(self, world):
        tenant, class_id, _ = world
        march = create_unit(tenant, class_id, "March", "2026-03-01", "2026-03-31")
        assert unit_session_dates(tenant, march, TODAY) == [
            "2026-03-07", "2026-03-14", "2026-03-21", "2026-03-28"]

    def test_future_cancelled_session_is_left_out_of_the_projection(self, world):
        from vessel_engine.db import _db, _p
        from vessel_engine.modules.class_tracker.db import get_or_create_session
        tenant, class_id, _ = world
        march = create_unit(tenant, class_id, "March", "2026-03-01", "2026-03-31")
        get_or_create_session(tenant, class_id, "2026-03-14")
        _db(tenant).execute(f"UPDATE {_p(tenant)}_class_sessions SET status = 'cancelled' "
                            f"WHERE class_id = ? AND session_date = ?", (class_id, "2026-03-14"))
        _db(tenant).commit()
        assert unit_session_dates(tenant, march, TODAY) == ["2026-03-07", "2026-03-21", "2026-03-28"]

    def test_a_class_with_no_weekday_projects_nothing(self, world):
        from vessel_engine.db import _db, _p
        tenant, class_id, _ = world
        _db(tenant).execute(f"UPDATE {_p(tenant)}_classes SET schedule_day = '' WHERE id = ?", (class_id,))
        _db(tenant).commit()
        march = create_unit(tenant, class_id, "March", "2026-03-01", "2026-03-31")
        assert unit_session_dates(tenant, march, TODAY) == []

    def test_cancelled_session_is_left_out_even_though_it_is_a_saturday(self, world):
        from vessel_engine.db import _db, _p
        from vessel_engine.modules.class_tracker.db import get_or_create_session
        tenant, class_id, unit = world
        get_or_create_session(tenant, class_id, "2026-01-10")
        _db(tenant).execute(f"UPDATE {_p(tenant)}_class_sessions SET status = 'cancelled' "
                            f"WHERE class_id = ? AND session_date = ?", (class_id, "2026-01-10"))
        _db(tenant).commit()
        assert "2026-01-10" not in unit_session_dates(tenant, unit, TODAY)
        assert len(unit_session_dates(tenant, unit, TODAY)) == 4

    def test_sessions_of_other_classes_are_not_mixed_in(self, world):
        from vessel_engine.db import create_class
        from vessel_engine.modules.class_tracker.db import get_or_create_session
        tenant, class_id, unit = world
        other = create_class(tenant, name="Other", schedule_day="Monday", schedule_time="19:00")
        get_or_create_session(tenant, other, "2026-01-12")
        assert unit_session_dates(tenant, unit, TODAY) == JANUARY_SATURDAYS


class TestUnitProgress:
    def test_counts_attended_for_each_enrolled_student(self, world):
        tenant, class_id, unit = world
        aya = _student(tenant, "Aya Sato", class_id)
        ben = _student(tenant, "Ben Ito", class_id)
        for day in JANUARY_SATURDAYS[:4]:
            _mark(tenant, aya, class_id, "present", day)
        _mark(tenant, ben, class_id, "late", JANUARY_SATURDAYS[0])
        _mark(tenant, ben, class_id, "absent", JANUARY_SATURDAYS[1])
        progress = unit_progress(tenant, unit["id"], TODAY)
        aya_row, ben_row = _row(progress, aya), _row(progress, ben)
        assert (aya_row["attended"], aya_row["total"], aya_row["required"]) == (4, 5, 4)  # 70% of 5 = 3.5 -> 4
        assert aya_row["status"] == "eligible"
        assert (ben_row["attended"], ben_row["to_go"], ben_row["status"]) == (1, 3, "cannot_qualify")

    def test_enrolled_student_with_no_marks_still_listed(self, world):
        tenant, class_id, unit = world
        cleo = _student(tenant, "Cleo Mori", class_id)
        row = _row(unit_progress(tenant, unit["id"], TODAY), cleo)
        assert (row["attended"], row["total"]) == (0, 5)

    def test_not_enrolled_but_marked_student_is_included(self, world):
        tenant, class_id, unit = world
        drop_in = _student(tenant, "Drop In")
        _mark(tenant, drop_in, class_id, "present", JANUARY_SATURDAYS[0])
        assert _row(unit_progress(tenant, unit["id"], TODAY), drop_in)["attended"] == 1

    def test_marks_outside_the_unit_dates_do_not_count(self, world):
        tenant, class_id, unit = world
        aya = _student(tenant, "Aya Sato", class_id)
        _mark(tenant, aya, class_id, "present", "2026-02-07")
        assert _row(unit_progress(tenant, unit["id"], TODAY), aya)["attended"] == 0

    def test_marks_for_a_different_class_do_not_count(self, world):
        from vessel_engine.db import create_class
        tenant, class_id, unit = world
        other = create_class(tenant, name="Other", schedule_day="Saturday", schedule_time="16:00")
        aya = _student(tenant, "Aya Sato", class_id)
        _mark(tenant, aya, other, "present", JANUARY_SATURDAYS[0])
        assert _row(unit_progress(tenant, unit["id"], TODAY), aya)["attended"] == 0

    def test_legacy_row_without_session_date_counts_by_check_in_day(self, world):
        from vessel_engine.db import _db, _p
        tenant, class_id, unit = world
        aya = _student(tenant, "Aya Sato", class_id)
        _db(tenant).execute(
            f"INSERT INTO {_p(tenant)}_attendance (id, client_id, class_id, notes, checked_in_at) "
            f"VALUES (?, ?, ?, 'present', '2026-01-10 14:05:00')", (str(uuid.uuid4()), aya, class_id))
        _db(tenant).commit()
        assert _row(unit_progress(tenant, unit["id"], TODAY), aya)["attended"] == 1

    def test_students_are_ordered_by_name(self, world):
        tenant, class_id, unit = world
        for name in ("Zoe Ando", "Aya Sato", "Ben Ito"):
            _student(tenant, name, class_id)
        names = [s["full_name"] for s in unit_progress(tenant, unit["id"], TODAY)["students"]]
        assert names == ["Aya Sato", "Ben Ito", "Zoe Ando"]

    def test_fixed_session_requirement(self, world):
        from vessel_engine.modules.showcases.db import update_unit
        tenant, class_id, unit = world
        update_unit(tenant, unit["id"], threshold_type="sessions", threshold_value=2)
        aya = _student(tenant, "Aya Sato", class_id)
        _mark(tenant, aya, class_id, "present", JANUARY_SATURDAYS[0])
        _mark(tenant, aya, class_id, "late", JANUARY_SATURDAYS[1])
        row = _row(unit_progress(tenant, unit["id"], TODAY), aya)
        assert (row["required"], row["status"]) == (2, "eligible")

    def test_unknown_unit_raises(self, world):
        from vessel_engine.modules.showcases.validation import ShowcaseUnitError
        tenant, _, _ = world
        with pytest.raises(ShowcaseUnitError, match="not found"):
            unit_progress(tenant, "missing", TODAY)
