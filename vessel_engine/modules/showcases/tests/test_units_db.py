"""Showcase units database layer, against a real provisioned vessel database."""
import pytest

from vessel_engine.modules.showcases.db import (
    create_unit,
    delete_unit,
    get_has_showcases,
    get_unit,
    list_units,
    set_has_showcases,
    update_unit,
)
from vessel_engine.modules.showcases.validation import ShowcaseUnitError


@pytest.fixture()
def vessel(provisioned_vessel, flask_app):
    """(tenant, class_id, other_class_id) inside an app context (db helpers read flask.g)."""
    from vessel_engine.db import create_class
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
        other_id = create_class(tenant, name="Short Form", schedule_day="Sunday", schedule_time="14:00")
        yield tenant, class_id, other_id


def _winter(tenant, class_id, **overrides):
    values = dict(name="Winter", start_date="2026-01-01", end_date="2026-03-31")
    return create_unit(tenant, class_id, **{**values, **overrides})


class TestClassSwitch:
    def test_off_by_default(self, vessel):
        tenant, class_id, _ = vessel
        assert get_has_showcases(tenant, class_id) is False

    def test_switch_on_then_off(self, vessel):
        tenant, class_id, _ = vessel
        set_has_showcases(tenant, class_id, True)
        assert get_has_showcases(tenant, class_id) is True
        set_has_showcases(tenant, class_id, False)
        assert get_has_showcases(tenant, class_id) is False

    def test_switching_off_keeps_the_units(self, vessel):
        tenant, class_id, _ = vessel
        _winter(tenant, class_id)
        set_has_showcases(tenant, class_id, True)
        set_has_showcases(tenant, class_id, False)
        assert len(list_units(tenant, class_id)) == 1

    def test_unknown_class_raises(self, vessel):
        tenant, _, _ = vessel
        with pytest.raises(ShowcaseUnitError, match="Class not found"):
            set_has_showcases(tenant, "no-such-class", True)


class TestCreate:
    def test_defaults_to_70_percent(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        assert (unit["threshold_type"], unit["threshold_value"]) == ("percent", 70)

    def test_fixed_session_requirement(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id, threshold_type="sessions", threshold_value=8)
        assert (unit["threshold_type"], unit["threshold_value"]) == ("sessions", 8)

    def test_units_list_earliest_first(self, vessel):
        tenant, class_id, _ = vessel
        _winter(tenant, class_id, name="Spring", start_date="2026-04-01", end_date="2026-06-30")
        _winter(tenant, class_id)
        assert [u["name"] for u in list_units(tenant, class_id)] == ["Winter", "Spring"]

    def test_overlap_in_same_class_is_rejected(self, vessel):
        tenant, class_id, _ = vessel
        _winter(tenant, class_id)
        with pytest.raises(ShowcaseUnitError, match="overlap"):
            _winter(tenant, class_id, name="Clash", start_date="2026-03-31", end_date="2026-05-01")
        assert len(list_units(tenant, class_id)) == 1

    def test_other_classes_may_use_the_same_dates(self, vessel):
        tenant, class_id, other_id = vessel
        _winter(tenant, class_id)
        _winter(tenant, other_id)
        assert len(list_units(tenant, other_id)) == 1

    def test_invalid_input_stores_nothing(self, vessel):
        tenant, class_id, _ = vessel
        with pytest.raises(ShowcaseUnitError):
            _winter(tenant, class_id, threshold_value=150)
        assert list_units(tenant, class_id) == []

    def test_unknown_class_raises(self, vessel):
        tenant, _, _ = vessel
        with pytest.raises(ShowcaseUnitError, match="Class not found"):
            _winter(tenant, "no-such-class")


class TestUpdate:
    def test_changes_only_the_fields_passed(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        changed = update_unit(tenant, unit["id"], threshold_type="sessions", threshold_value=9)
        assert (changed["name"], changed["start_date"]) == ("Winter", "2026-01-01")
        assert (changed["threshold_type"], changed["threshold_value"]) == ("sessions", 9)

    def test_can_keep_its_own_dates_without_clashing_with_itself(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        assert update_unit(tenant, unit["id"], name="Winter 2026")["name"] == "Winter 2026"

    def test_moving_into_another_unit_is_rejected(self, vessel):
        tenant, class_id, _ = vessel
        _winter(tenant, class_id)
        spring = _winter(tenant, class_id, name="Spring", start_date="2026-04-01", end_date="2026-06-30")
        with pytest.raises(ShowcaseUnitError, match="overlap"):
            update_unit(tenant, spring["id"], start_date="2026-03-15")
        assert get_unit(tenant, spring["id"])["start_date"] == "2026-04-01"

    def test_unknown_unit_and_unknown_field(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        with pytest.raises(ShowcaseUnitError, match="not found"):
            update_unit(tenant, "missing", name="X")
        with pytest.raises(ShowcaseUnitError, match="class_id"):
            update_unit(tenant, unit["id"], class_id="other")


class TestDelete:
    def test_delete_then_gone(self, vessel):
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        assert delete_unit(tenant, unit["id"]) is True
        assert get_unit(tenant, unit["id"]) is None
        assert delete_unit(tenant, unit["id"]) is False

    def test_delete_never_touches_attendance(self, vessel):
        from vessel_engine.db import _db, _p
        tenant, class_id, _ = vessel
        unit = _winter(tenant, class_id)
        before = _db(tenant).execute(f"SELECT COUNT(*) FROM {_p(tenant)}_attendance").fetchone()[0]
        delete_unit(tenant, unit["id"])
        after = _db(tenant).execute(f"SELECT COUNT(*) FROM {_p(tenant)}_attendance").fetchone()[0]
        assert before == after
