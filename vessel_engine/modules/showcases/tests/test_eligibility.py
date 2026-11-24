"""Showcase eligibility rules: pure functions, no database."""
import pytest

from vessel_engine.modules.showcases.eligibility import (
    STATUS_CAN_QUALIFY,
    STATUS_CANNOT_QUALIFY,
    STATUS_ELIGIBLE,
    classify,
    count_pending,
    evaluate,
    required_sessions,
)

TODAY = "2026-02-10"
PAST = ["2026-01-06", "2026-01-13", "2026-01-20", "2026-01-27"]


class TestRequiredSessions:
    @pytest.mark.parametrize("percent, total, expected", [
        (70, 12, 9),    # 8.4 rounds up
        (70, 10, 7),    # exact
        (100, 12, 12),
        (1, 12, 1),     # never zero while there are sessions
        (50, 3, 2),     # 1.5 rounds up
    ])
    def test_percent_rounds_up(self, percent, total, expected):
        assert required_sessions("percent", percent, total) == expected

    def test_fixed_number_ignores_the_total(self):
        assert required_sessions("sessions", 8, 12) == 8
        assert required_sessions("sessions", 8, 5) == 8


class TestClassify:
    def test_eligible_at_exactly_the_requirement(self):
        assert classify(attended=9, pending=0, required=9, total_sessions=12) == STATUS_ELIGIBLE

    def test_can_qualify_when_remaining_sessions_are_enough(self):
        assert classify(attended=7, pending=2, required=9, total_sessions=12) == STATUS_CAN_QUALIFY

    def test_cannot_qualify_when_even_all_remaining_is_not_enough(self):
        assert classify(attended=7, pending=1, required=9, total_sessions=12) == STATUS_CANNOT_QUALIFY

    def test_unit_without_sessions_decides_nothing(self):
        assert classify(attended=0, pending=0, required=0, total_sessions=0) == STATUS_CAN_QUALIFY

    def test_fixed_requirement_larger_than_the_unit_is_unreachable(self):
        assert classify(attended=5, pending=0, required=14, total_sessions=5) == STATUS_CANNOT_QUALIFY


class TestCountPending:
    def test_future_sessions_are_pending(self):
        assert count_pending(["2026-02-17", "2026-02-24"], {}, TODAY) == 2

    def test_today_is_pending_only_until_marked(self):
        assert count_pending([TODAY], {}, TODAY) == 1
        assert count_pending([TODAY], {TODAY: "absent"}, TODAY) == 0

    def test_unmarked_past_session_is_a_miss_not_pending(self):
        assert count_pending(PAST, {}, TODAY) == 0


class TestEvaluate:
    def test_present_and_late_count_absent_does_not(self):
        marks = {PAST[0]: "present", PAST[1]: "late", PAST[2]: "absent"}
        result = evaluate(PAST, marks, "sessions", 3, TODAY)
        assert (result["attended"], result["total"], result["to_go"]) == (2, 4, 1)
        assert result["status"] == STATUS_CANNOT_QUALIFY  # one missed, nothing left to attend

    def test_becomes_eligible_and_to_go_hits_zero(self):
        marks = {day: "present" for day in PAST[:3]}
        result = evaluate(PAST, marks, "percent", 70, TODAY)  # 70% of 4 = 3
        assert (result["required"], result["to_go"], result["status"]) == (3, 0, STATUS_ELIGIBLE)

    def test_marks_on_dates_outside_the_unit_are_ignored(self):
        result = evaluate(PAST, {"2026-05-05": "present"}, "sessions", 1, TODAY)
        assert result["attended"] == 0

    def test_mid_unit_can_still_qualify(self):
        dates = PAST + ["2026-02-17", "2026-02-24"]
        marks = {PAST[0]: "present", PAST[1]: "present", PAST[2]: "absent", PAST[3]: "present"}
        result = evaluate(dates, marks, "percent", 70, TODAY)  # 70% of 6 = 5
        assert (result["attended"], result["required"], result["pending"]) == (3, 5, 2)
        assert result["status"] == STATUS_CAN_QUALIFY


class TestLongestStreak:
    DAYS = ["2026-01-03", "2026-01-10", "2026-01-17", "2026-01-24", "2026-01-31"]

    def test_counts_the_longest_consecutive_attended_run(self):
        from vessel_engine.modules.showcases.eligibility import longest_streak
        marks = {self.DAYS[0]: "present", self.DAYS[1]: "late", self.DAYS[2]: "absent",
                 self.DAYS[3]: "present", self.DAYS[4]: "present"}
        assert longest_streak(self.DAYS, marks) == 2

    def test_an_unmarked_session_breaks_the_run(self):
        from vessel_engine.modules.showcases.eligibility import longest_streak
        marks = {self.DAYS[0]: "present", self.DAYS[2]: "present", self.DAYS[3]: "present"}
        assert longest_streak(self.DAYS, marks) == 2

    def test_no_sessions_or_no_marks_is_zero(self):
        from vessel_engine.modules.showcases.eligibility import longest_streak
        assert longest_streak([], {}) == 0
        assert longest_streak(self.DAYS, {}) == 0

    def test_marks_on_days_that_are_not_sessions_are_ignored(self):
        from vessel_engine.modules.showcases.eligibility import longest_streak
        assert longest_streak(self.DAYS, {"2026-01-04": "present", "2026-01-05": "present"}) == 0
