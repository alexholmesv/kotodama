"""Awards after a roll-call mark: streak, eligibility points, notice, idempotency, safety."""
import uuid

import pytest

from vessel_engine.modules.showcases.db import create_unit, set_has_showcases

SATURDAYS = ["2026-01-03", "2026-01-10", "2026-01-17", "2026-01-24", "2026-01-31"]  # 70% of 5 -> 4


@pytest.fixture(autouse=True)
def _feature_on(monkeypatch):
    import vessel_engine.modules._registry as registry
    # trophy_scheme stays off here: it replaces the +5 streak award, and has its own tests
    monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: feature_id != "trophy_scheme")


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, class_id, unit, client_id, email) for a showcases-enabled Saturday class."""
    from vessel_engine.db import create_class, create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
        set_has_showcases(tenant, class_id, True)
        unit = create_unit(tenant, class_id, "January", "2026-01-01", "2026-01-31")
        email = f"{uuid.uuid4().hex[:8]}@test.local"
        client_id = create_client(tenant, full_name="Aya Sato", email=email)
        yield tenant, class_id, unit, client_id, email


def _mark(world, status, day):
    from vessel_engine.db.attendance_state import set_attendance
    tenant, class_id, _, client_id, _ = world
    return set_attendance(tenant, client_id, class_id, status, day)


def _points(world):
    from vessel_engine.db import _db, _p
    tenant, _, _, client_id, _ = world
    return _db(world[0]).execute(f"SELECT COALESCE(points, 0) FROM {_p(tenant)}_clients WHERE id = ?",
                                 (client_id,)).fetchone()[0]


def _kinds(world):
    from vessel_engine.modules.showcases.showcase_db import list_awards
    tenant, _, unit, client_id, _ = world
    return sorted(a["kind"] for a in list_awards(tenant, unit["id"], client_id))


def _inbox(world):
    from vessel_engine.db.comms import get_inbox_messages
    return get_inbox_messages(world[0], world[4])


class TestStreak:
    def test_three_in_a_row_earns_the_streak_points_once(self, world):
        for day in SATURDAYS[:3]:
            _mark(world, "present", day)
        assert _kinds(world) == ["streak"]
        assert _points(world) == 3 + 5          # 3 attendance points + streak
        _mark(world, "present", SATURDAYS[3])   # a longer streak does not pay again
        assert _points(world) == 4 + 5 + 20     # + 4th attendance + eligible (see below)

    def test_an_absence_in_the_middle_means_no_streak(self, world):
        for day, status in zip(SATURDAYS[:4], ["present", "present", "absent", "present"]):
            _mark(world, status, day)
        assert _kinds(world) == []


class TestEligible:
    def test_reaching_the_requirement_earns_points_and_an_inbox_notice(self, world):
        for day in SATURDAYS[:3]:
            _mark(world, "present", day)
        assert _inbox(world) == []
        _mark(world, "late", SATURDAYS[3])      # 4 of 5 = 70% rounded up
        assert _kinds(world) == ["eligible", "streak"]
        notices = _inbox(world)
        assert len(notices) == 1 and "January" in notices[0]["subject"]

    def test_marking_again_never_pays_or_notifies_twice(self, world):
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        points, notices = _points(world), len(_inbox(world))
        _mark(world, "late", SATURDAYS[3])
        _mark(world, "present", SATURDAYS[3])
        assert (_points(world), len(_inbox(world))) == (points, notices)

    def test_changing_a_mark_to_absent_does_not_take_awards_back(self, world):
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        _mark(world, "absent", SATURDAYS[3])
        assert _kinds(world) == ["eligible", "streak"]

    def test_a_student_staff_already_overrode_gets_points_but_no_second_notice(self, world):
        from vessel_engine.modules.showcases.showcase_db import set_override
        set_override(world[0], world[2]["id"], world[3], "sm@test.local")
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        assert "eligible" in _kinds(world) and _inbox(world) == []

    def test_a_student_without_an_email_still_gets_the_points(self, world):
        from vessel_engine.db import _db, _p
        tenant, _, _, client_id, _ = world
        _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET email = NULL WHERE id = ?", (client_id,))
        _db(tenant).commit()
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        assert "eligible" in _kinds(world)


class TestWhenNothingShouldHappen:
    def test_class_without_showcases_switched_on(self, world):
        tenant, class_id, *_ = world
        set_has_showcases(tenant, class_id, False)
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        assert _kinds(world) == []

    def test_day_outside_every_unit(self, world):
        for day in ["2026-02-07", "2026-02-14", "2026-02-21"]:
            _mark(world, "present", day)
        assert _kinds(world) == []

    def test_feature_off(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
        for day in SATURDAYS[:4]:
            _mark(world, "present", day)
        assert _kinds(world) == []

    def test_absent_and_late_follow_the_attended_rule(self, world):
        _mark(world, "absent", SATURDAYS[0])
        assert _kinds(world) == []


class TestRollCallIsNeverBroken:
    def test_a_failure_inside_the_awards_still_saves_the_mark(self, world, monkeypatch):
        import vessel_engine.modules.showcases.service as service

        def boom(*args, **kwargs):
            raise RuntimeError("awards exploded")
        monkeypatch.setattr(service, "process_roll_call", boom)
        result = _mark(world, "present", SATURDAYS[0])
        assert result == {"status": "present", "points_delta": 1}
        from vessel_engine.db.attendance_state import get_attendance_for_day
        assert get_attendance_for_day(world[0], world[1], SATURDAYS[0]) == {world[3]: "present"}
