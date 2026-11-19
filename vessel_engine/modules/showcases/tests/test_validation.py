"""Showcase unit validation: pure functions, no database."""
import pytest

from vessel_engine.modules.showcases.validation import (
    ShowcaseUnitError,
    clean_date_range,
    clean_name,
    clean_threshold,
    find_overlap,
    parse_iso_date,
)


class TestName:
    def test_trims_whitespace(self):
        assert clean_name("  Winter Showcase ") == "Winter Showcase"

    @pytest.mark.parametrize("raw", [None, "", "   ", 42])
    def test_rejects_blank_or_non_text(self, raw):
        with pytest.raises(ShowcaseUnitError):
            clean_name(raw)

    def test_rejects_over_long_name(self):
        with pytest.raises(ShowcaseUnitError):
            clean_name("x" * 81)

    def test_accepts_the_maximum_length(self):
        assert len(clean_name("x" * 80)) == 80


class TestDates:
    def test_parses_iso_date(self):
        assert parse_iso_date("2026-03-31", "Start date").isoformat() == "2026-03-31"

    @pytest.mark.parametrize("raw", ["", None, "2026-3-1", "20260301", "31/03/2026", "2026-02-30"])
    def test_rejects_malformed_or_impossible_dates(self, raw):
        with pytest.raises(ShowcaseUnitError):
            parse_iso_date(raw, "Start date")

    def test_single_day_range_is_allowed(self):
        assert clean_date_range("2026-03-01", "2026-03-01") == ("2026-03-01", "2026-03-01")

    def test_end_before_start_is_rejected(self):
        with pytest.raises(ShowcaseUnitError, match="before the start"):
            clean_date_range("2026-03-02", "2026-03-01")


class TestThreshold:
    @pytest.mark.parametrize("value", [1, 70, 100, "70", 70.0])
    def test_valid_percent(self, value):
        assert clean_threshold("percent", value) == ("percent", int(value))

    @pytest.mark.parametrize("value", [0, -5, 101])
    def test_percent_out_of_range(self, value):
        with pytest.raises(ShowcaseUnitError):
            clean_threshold("percent", value)

    def test_sessions_may_exceed_100(self):
        assert clean_threshold("sessions", 150) == ("sessions", 150)

    def test_sessions_must_be_at_least_one(self):
        with pytest.raises(ShowcaseUnitError):
            clean_threshold("sessions", 0)

    @pytest.mark.parametrize("value", [7.5, "7.5", "abc", None, True, False])
    def test_rejects_non_whole_numbers(self, value):
        with pytest.raises(ShowcaseUnitError):
            clean_threshold("percent", value)

    @pytest.mark.parametrize("kind", ["", None, "fraction", "PERCENT"])
    def test_rejects_unknown_type(self, kind):
        with pytest.raises(ShowcaseUnitError):
            clean_threshold(kind, 70)


class TestOverlap:
    UNITS = [{"id": "a", "name": "A", "start_date": "2026-01-01", "end_date": "2026-03-31"}]

    def test_overlapping_range_is_found(self):
        assert find_overlap(self.UNITS, "2026-03-01", "2026-04-30")["id"] == "a"

    def test_touching_on_the_boundary_day_counts_as_overlap(self):
        assert find_overlap(self.UNITS, "2026-03-31", "2026-06-30") is not None

    def test_adjacent_days_do_not_overlap(self):
        assert find_overlap(self.UNITS, "2026-04-01", "2026-06-30") is None

    def test_range_inside_another_overlaps(self):
        assert find_overlap(self.UNITS, "2026-02-01", "2026-02-02") is not None

    def test_a_unit_never_overlaps_itself(self):
        assert find_overlap(self.UNITS, "2026-01-01", "2026-03-31", exclude_id="a") is None
