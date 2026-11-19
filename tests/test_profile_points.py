"""Profile points total: the live clients.points wins, the legacy identity value is only a fallback."""
from vessel_engine.db.profile_points import profile_points


def test_live_client_points_are_shown_when_identity_has_none():
    assert profile_points({"points": 10}, {"points": 0}) == 10  # the showcase-award bug: Profile showed 0


def test_live_client_points_win_over_a_legacy_identity_value():
    assert profile_points({"points": 10}, {"points": 99}) == 10


def test_identity_value_is_only_a_fallback_for_a_zero_total():
    assert profile_points({"points": 0}, {"points": 7}) == 7


def test_missing_rows_and_null_points_count_as_zero():
    assert profile_points(None, None) == 0
    assert profile_points({"points": None}, {}) == 0
