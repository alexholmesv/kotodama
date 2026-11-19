"""Showcase, sign-ups, overrides and awards against a real provisioned vessel database."""
import uuid

import pytest

from vessel_engine.modules.showcases.config import AWARD_ELIGIBLE, AWARD_STREAK
from vessel_engine.modules.showcases.db import create_unit, delete_unit
from vessel_engine.modules.showcases.showcase_db import (
    add_signup, clear_override, get_showcase, grant_award, is_signed_up, list_awards,
    list_override_ids, list_signups, remove_signup, save_showcase, set_override, set_signups_closed,
)
from vessel_engine.modules.showcases.validation import ShowcaseUnitError


@pytest.fixture()
def world(provisioned_vessel, flask_app):
    """(tenant, unit, client_id) inside an app context."""
    from vessel_engine.db import create_class, create_client
    tenant = provisioned_vessel[0]
    with flask_app.app_context():
        class_id = create_class(tenant, name="Long Form", schedule_day="Saturday", schedule_time="14:00")
        unit = create_unit(tenant, class_id, "Winter", "2026-01-01", "2026-03-31")
        client_id = create_client(tenant, full_name="Aya Sato", email=f"{uuid.uuid4().hex[:8]}@test.local")
        yield tenant, unit, client_id


def _points(tenant, client_id):
    from vessel_engine.db import _db, _p
    return _db(tenant).execute(f"SELECT points FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()[0]


class TestShowcase:
    def test_unsaved_showcase_reads_as_defaults(self, world):
        tenant, unit, _ = world
        showcase = get_showcase(tenant, unit["id"])
        assert (showcase["show_date"], showcase["venue"], showcase["signups_closed"]) == (None, "", 0)

    def test_save_stores_date_venue_notes_and_blank_date_means_tba(self, world):
        tenant, unit, _ = world
        saved = save_showcase(tenant, unit["id"], "2026-04-05", "  Tokyo Comedy Store ", "Doors 18:30")
        assert (saved["show_date"], saved["venue"], saved["notes"]) == ("2026-04-05", "Tokyo Comedy Store", "Doors 18:30")
        assert save_showcase(tenant, unit["id"], "", "Somewhere")["show_date"] is None

    @pytest.mark.parametrize("date", ["2026-13-01", "next week", "2026-4-5"])
    def test_bad_date_is_rejected(self, world, date):
        tenant, unit, _ = world
        with pytest.raises(ShowcaseUnitError):
            save_showcase(tenant, unit["id"], date)

    def test_long_venue_and_notes_are_rejected(self, world):
        tenant, unit, _ = world
        with pytest.raises(ShowcaseUnitError, match="Venue"):
            save_showcase(tenant, unit["id"], None, "x" * 121)
        with pytest.raises(ShowcaseUnitError, match="Notes"):
            save_showcase(tenant, unit["id"], None, "", "x" * 1001)

    def test_closing_signups_keeps_date_and_venue_and_saving_keeps_closed(self, world):
        tenant, unit, _ = world
        save_showcase(tenant, unit["id"], "2026-04-05", "Hall")
        assert set_signups_closed(tenant, unit["id"], True)["signups_closed"] == 1
        after = save_showcase(tenant, unit["id"], "2026-04-12", "Hall")
        assert (after["show_date"], after["signups_closed"]) == ("2026-04-12", 1)
        assert set_signups_closed(tenant, unit["id"], False)["signups_closed"] == 0


class TestSignups:
    def test_sign_up_is_idempotent_and_withdraw_reports_whether_anything_changed(self, world):
        tenant, unit, client = world
        assert add_signup(tenant, unit["id"], client) is True
        assert add_signup(tenant, unit["id"], client) is False
        assert is_signed_up(tenant, unit["id"], client)
        assert [s["full_name"] for s in list_signups(tenant, unit["id"])] == ["Aya Sato"]
        assert remove_signup(tenant, unit["id"], client) is True
        assert remove_signup(tenant, unit["id"], client) is False
        assert list_signups(tenant, unit["id"]) == []


class TestOverrides:
    def test_set_and_clear(self, world):
        tenant, unit, client = world
        assert set_override(tenant, unit["id"], client, "sm@test.local") is True
        assert set_override(tenant, unit["id"], client, "sm@test.local") is False
        assert list_override_ids(tenant, unit["id"]) == {client}
        assert clear_override(tenant, unit["id"], client) is True
        assert list_override_ids(tenant, unit["id"]) == set()


class TestAwards:
    def test_award_adds_points_once_per_student_unit_and_kind(self, world):
        tenant, unit, client = world
        before = _points(tenant, client) or 0
        assert grant_award(tenant, unit["id"], client, AWARD_ELIGIBLE, 20) is True
        assert grant_award(tenant, unit["id"], client, AWARD_ELIGIBLE, 20) is False
        assert _points(tenant, client) == before + 20

    def test_different_kinds_are_separate_awards(self, world):
        tenant, unit, client = world
        grant_award(tenant, unit["id"], client, AWARD_ELIGIBLE, 20)
        grant_award(tenant, unit["id"], client, AWARD_STREAK, 5)
        assert {a["kind"] for a in list_awards(tenant, unit["id"], client)} == {AWARD_ELIGIBLE, AWARD_STREAK}


class TestDeletingAUnit:
    def test_showcase_signups_and_overrides_go_but_awards_stay(self, world):
        tenant, unit, client = world
        save_showcase(tenant, unit["id"], "2026-04-05", "Hall")
        add_signup(tenant, unit["id"], client)
        set_override(tenant, unit["id"], client)
        grant_award(tenant, unit["id"], client, AWARD_ELIGIBLE, 20)
        assert delete_unit(tenant, unit["id"]) is True
        assert list_signups(tenant, unit["id"]) == [] and list_override_ids(tenant, unit["id"]) == set()
        assert get_showcase(tenant, unit["id"])["venue"] == ""
        assert len(list_awards(tenant, unit["id"])) == 1
