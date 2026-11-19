"""Showcase gamification constants, in one place (decided 2026-11-19, Alex).

Awards are given once per student and unit (the awards table's primary key) and are never
taken back. A manual override by staff notifies the student but gives no points.
"""
MODULE_ID = "showcases"      # the feature flag / registry key

STREAK_LENGTH = 3            # consecutive attended sessions of a unit
STREAK_POINTS = 5
ELIGIBLE_POINTS = 20

AWARD_STREAK = "streak"
AWARD_ELIGIBLE = "eligible"
AWARD_KINDS = (AWARD_STREAK, AWARD_ELIGIBLE)
AWARD_POINTS = {AWARD_STREAK: STREAK_POINTS, AWARD_ELIGIBLE: ELIGIBLE_POINTS}
