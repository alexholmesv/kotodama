"""Awarding: once only, points, passes, baseline (no backfill), streaks, Iron Attendance, hooks."""
import uuid
from datetime import date, timedelta

import pytest

from vessel_engine.modules.trophy_scheme import hook as hook_mod
from vessel_engine.modules.trophy_scheme.db import ensure_baseline
from vessel_engine.modules.trophy_scheme.metrics import months_ago, student_metrics
from vessel_engine.modules.trophy_scheme.service import award_trophies

FIRST_SATURDAY = date(2026, 1, 3)


def saturdays(n, start=FIRST_SATURDAY):
    return [(start + timedelta(weeks=i)).isoformat() for i in range(n)]


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, class_id) for a Saturday class; the vessel is baselined while still empty."""
    from vessel_engine.db import create_class
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
        ensure_baseline(tenant, "2026-01-01")
        yield tenant, class_id


def _student(tenant, class_id=None, enrolled_at="2026-01-01"):
    from vessel_engine.db import _db, _p, create_client
    client_id = create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@test.local")
    if class_id:
        _db(tenant).execute(f"INSERT INTO {_p(tenant)}_enrollments (id, client_id, class_id, enrolled_at) "
                            f"VALUES (?, ?, ?, ?)", (str(uuid.uuid4()), client_id, class_id, enrolled_at))
        _db(tenant).commit()
    return client_id


def _mark(tenant, client_id, class_id, days, status="present"):
    from vessel_engine.db.attendance_state import set_attendance
    for day in days:
        set_attendance(tenant, client_id, class_id, status, day)


def _points(tenant, client_id):
    from vessel_engine.db import _db, _p
    return _db(tenant).execute(f"SELECT COALESCE(points, 0) FROM {_p(tenant)}_clients WHERE id = ?",
                               (client_id,)).fetchone()[0]


def _set_points(tenant, client_id, points):
    from vessel_engine.db import _db, _p
    _db(tenant).execute(f"UPDATE {_p(tenant)}_clients SET points = ? WHERE id = ?", (points, client_id))
    _db(tenant).commit()


def _slugs(awarded):
    return {t["slug"] for t in awarded}


class TestOnceAndPoints:
    def test_first_class_awards_trophy_and_points_once(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))
        # attendance itself pays +1; the trophy adds its own 2
        assert _points(tenant, cid) == 1
        first = award_trophies(tenant, cid, "2026-01-10")
        assert _slugs(first) == {"first_class"}
        assert first[0]["points"] == 2 and _points(tenant, cid) == 3
        assert award_trophies(tenant, cid, "2026-01-10") == []
        assert _points(tenant, cid) == 3

    def test_ten_classes_and_streaks_award_decided_points(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        days = saturdays(10)
        _mark(tenant, cid, class_id, days)
        awarded = award_trophies(tenant, cid, "2026-03-10")
        assert _slugs(awarded) == {"first_class", "classes_10", "streak_6", "streak_9"}
        assert sum(t["points"] for t in awarded) == 2 + 3 + 6 + 12
        assert _points(tenant, cid) == 10 + 23    # 10 attendance points + 23 trophy points

    def test_absence_resets_the_streak(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        days = saturdays(11)
        _mark(tenant, cid, class_id, days[:5] + days[6:])
        _mark(tenant, cid, class_id, [days[5]], status="absent")
        assert student_metrics(tenant, cid, "2026-03-20")["best_streak"] == 5
        assert "streak_6" not in _slugs(award_trophies(tenant, cid, "2026-03-20"))

    def test_cancelled_session_is_skipped_not_a_miss(self, world):
        from vessel_engine.db import _db, _p
        from vessel_engine.modules.class_tracker.db import get_or_create_session
        tenant, class_id = world
        cid = _student(tenant, class_id)
        days = saturdays(7)
        get_or_create_session(tenant, class_id, days[3])
        _db(tenant).execute(f"UPDATE {_p(tenant)}_class_sessions SET status = 'cancelled' "
                            f"WHERE class_id = ? AND session_date = ?", (class_id, days[3]))
        _db(tenant).commit()
        _mark(tenant, cid, class_id, days[:3] + days[4:])
        assert student_metrics(tenant, cid, "2026-02-21")["best_streak"] == 6

    def test_unmarked_past_session_ends_the_streak(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        days = saturdays(8)
        _mark(tenant, cid, class_id, days[:3] + days[4:])           # days[3] never marked
        assert student_metrics(tenant, cid, "2026-03-01")["best_streak"] == 4

    def test_todays_unmarked_session_does_not_break_a_run(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        days = saturdays(6)
        _mark(tenant, cid, class_id, days[:5])                       # days[5] is today, roll call not done yet
        assert student_metrics(tenant, cid, days[5])["best_streak"] == 5

    def test_trophy_points_can_unlock_a_milestone_in_the_same_call(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))                   # balance 1
        _set_points(tenant, cid, 47)
        awarded = award_trophies(tenant, cid, "2026-01-10")          # first_class +2 -> 49... lifetime 49
        assert _slugs(awarded) == {"first_class"}
        _set_points(tenant, cid, 48)
        # a fresh student: first_class +2 takes 48 to 50, which unlocks Rising Star (0 points) in a second pass
        other = _student(tenant, class_id)
        _mark(tenant, other, class_id, saturdays(1))
        _set_points(tenant, other, 48)
        assert _slugs(award_trophies(tenant, other, "2026-01-10")) == {"first_class", "rising_star"}
        assert _points(tenant, other) == 50

    def test_lifetime_milestone_counts_points_spent_on_promotions(self, world):
        from vessel_engine.modules.promotions import db as pdb
        from vessel_engine.db import _db, _p
        tenant, class_id = world
        cid = _student(tenant, class_id)
        pdb.ensure_schema(tenant)
        _db(tenant).execute(
            f"INSERT INTO {_p(tenant)}_promotion_redemptions (id, promotion_id, client_id, title, badge, icon, cost) "
            f"VALUES (?, ?, ?, 'x', 'x', 'star', 45)", (str(uuid.uuid4()), "p", cid))
        _db(tenant).commit()
        _set_points(tenant, cid, 10)
        assert student_metrics(tenant, cid)["lifetime_points"] == 55
        assert "rising_star" in _slugs(award_trophies(tenant, cid))

    def test_each_award_row_records_its_points(self, world):
        from vessel_engine.db import _db, _p
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))
        award_trophies(tenant, cid, "2026-01-10")
        row = _db(tenant).execute(f"SELECT slug, points_awarded FROM {_p(tenant)}_trophies").fetchone()
        assert tuple(row) == ("first_class", 2)


class TestBaselineNoBackfill:
    def test_progress_before_the_scheme_started_earns_nothing(self, provisioned_vessel, flask_app):
        from vessel_engine.db import create_class
        tenant = provisioned_vessel[0]
        with flask_app.app_context():
            class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
            cid = _student(tenant, class_id)
            _mark(tenant, cid, class_id, saturdays(3))                # history before the scheme exists
            assert ensure_baseline(tenant, "2026-01-24") == 1
            assert award_trophies(tenant, cid, "2026-01-24") == []     # first_class is baselined, not paid
            assert _points(tenant, cid) == 3                           # only the 3 attendance points
            _mark(tenant, cid, class_id, saturdays(10)[3:])            # new progress: classes 4..10
            assert _slugs(award_trophies(tenant, cid, "2026-03-10")) == {"classes_10", "streak_6", "streak_9"}

    def test_baseline_runs_once(self, world):
        tenant, _ = world
        assert ensure_baseline(tenant, "2026-01-01") == 0

    def test_a_student_added_later_is_not_baselined(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))
        assert _slugs(award_trophies(tenant, cid, "2026-01-10")) == {"first_class"}


class TestIronAttendance:
    TODAY = date(2026, 4, 18)                                          # a Saturday

    def test_months_ago_clamps_to_month_end(self):
        assert months_ago(date(2026, 5, 31), 3) == date(2026, 2, 28)
        assert months_ago(date(2026, 4, 18), 3) == date(2026, 1, 18)

    def test_no_miss_for_three_months(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id, enrolled_at="2025-12-01")
        _mark(tenant, cid, class_id, saturdays(16))                   # Jan 3 .. Apr 18
        assert student_metrics(tenant, cid, self.TODAY.isoformat())["iron_attendance"] == 1
        assert "iron_attendance" in _slugs(award_trophies(tenant, cid, self.TODAY.isoformat()))

    def test_one_miss_in_the_window_fails(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id, enrolled_at="2025-12-01")
        days = saturdays(16)
        _mark(tenant, cid, class_id, days[:6] + days[7:])
        assert student_metrics(tenant, cid, self.TODAY.isoformat())["iron_attendance"] == 0

    def test_a_newcomer_cannot_qualify(self, world):
        tenant, class_id = world
        cid = _student(tenant, class_id, enrolled_at="2026-02-01")
        _mark(tenant, cid, class_id, saturdays(16)[6:])               # first class Feb 14
        assert student_metrics(tenant, cid, self.TODAY.isoformat())["iron_attendance"] == 0


class TestHooks:
    def test_roll_call_hook_is_a_noop_when_the_scheme_is_off(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: False)
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))
        assert _points(tenant, cid) == 1                              # no trophy points

    def test_roll_call_awards_when_the_scheme_is_on(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        monkeypatch.setattr(registry, "feature_enabled", lambda tenant, feature_id: feature_id == "trophy_scheme")
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))
        assert _points(tenant, cid) == 3                              # +1 attendance, +2 Curtain Up

    def test_shared_trophy_function_delegates_only_when_on(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        from vessel_engine.db.bigyes.trophies import _check_and_award_trophies
        tenant, class_id = world
        cid = _student(tenant, class_id)
        email = _email(tenant, cid)
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: False)
        _mark(tenant, cid, class_id, saturdays(1))
        assert hook_mod.award_if_enabled(tenant, email) is None
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: f == "trophy_scheme")
        assert _slugs(_check_and_award_trophies(tenant, email)) == {"first_class"}

    def test_a_broken_scheme_never_raises_into_roll_call(self, world, monkeypatch):
        import vessel_engine.modules._registry as registry
        import vessel_engine.modules.trophy_scheme.service as service
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: True)
        monkeypatch.setattr(service, "award_trophies", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        tenant, class_id = world
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(1))                    # must not raise
        assert _points(tenant, cid) == 1


def _email(tenant, client_id):
    from vessel_engine.db import _db, _p
    return _db(tenant).execute(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()[0]


class TestShowcaseInterplay:
    def test_showcase_trio_trophy_replaces_the_old_streak_award(self, world, monkeypatch):
        """Scheme on: the streak award is recorded but pays 0; the Showcase Trio trophy pays 10 instead of 5."""
        import vessel_engine.modules._registry as registry
        from vessel_engine.modules.showcases.db import create_unit, set_has_showcases
        from vessel_engine.modules.showcases.showcase_db import total_award_points
        monkeypatch.setattr(registry, "feature_enabled", lambda t, f: True)
        tenant, class_id = world
        set_has_showcases(tenant, class_id, True)
        create_unit(tenant, class_id, "January", "2026-01-01", "2026-01-31")
        cid = _student(tenant, class_id)
        _mark(tenant, cid, class_id, saturdays(3))                      # 3 in a row inside the unit
        from vessel_engine.db import _db, _p
        slugs = {r[0] for r in _db(tenant).execute(f"SELECT slug FROM {_p(tenant)}_trophies")}
        assert "showcase_trio" in slugs
        assert total_award_points(tenant, cid) == 0                      # streak award itself paid nothing
        trophy_points = _db(tenant).execute(
            f"SELECT SUM(points_awarded) FROM {_p(tenant)}_trophies").fetchone()[0]
        assert trophy_points == 2 + 10                                   # Curtain Up + Showcase Trio
