"""Trophy catalog and points for the performing-arts archetype (Phase 18.2, decided 2026-11-20).

ONE catalog feeds both the awarding code (service.py) and, later, the Backstage trophies page
and the student "up for grabs" strip. Every trophy has its own icon (a test enforces it).

`metric` names a number computed in metrics.py; a trophy is earned when metric >= target.
`points` are added to the student's balance once, at the moment the trophy is first earned,
and count toward lifetime points. Points-milestone trophies (lifetime 50/150/300) award 0.
Trophies are never taken back and never backfilled (see service.ensure_baseline).
"""
MODULE_ID = "trophy_scheme"

KIND_OPEN = "open"          # anyone can earn it, once
KIND_EXCLUSIVE = "exclusive"  # one winner per moment (showcase / challenge / session); can be won again each time

# Iron Attendance (decided 2026-11-23): rolling 3 months, student must have started attending at
# least 3 months ago. MIN_IRON_SESSIONS is Claude's own guard so a quiet stretch cannot award it.
IRON_MONTHS = 3
MIN_IRON_SESSIONS = 6


def _t(slug, name, description, icon, points, metric, target=1):
    return {"slug": slug, "name": name, "description": description, "icon": icon,
            "points": points, "metric": metric, "target": target, "kind": KIND_OPEN}


TROPHIES = [
    # ── Challenges (existing slugs, now with points) ─────────────────────────
    _t("first_scene", "First Scene", "Accept your very first challenge", "🎬", 2, "challenges_accepted", 1),
    _t("first_yes", 'First "Yes, And…"', "Submit your first challenge response", "🎭", 2, "responses_given", 1),
    _t("challenge_5", "Scene Veteran", "Accept 5 challenges", "🎪", 2, "challenges_accepted", 5),
    _t("challenge_10", "Stage Regular", "Accept 10 challenges", "🎯", 5, "challenges_accepted", 10),
    _t("challenge_15", "Daredevil", "Accept 15 challenges", "🔥", 8, "challenges_accepted", 15),
    _t("challenge_20", "Unstoppable", "Accept 20 challenges", "🌪️", 12, "challenges_accepted", 20),
    _t("winner_1", "Crowd Pleaser", "Win your first challenge", "👏", 3, "challenges_won", 1),
    _t("winner_5", "Five-Time Champion", "Win 5 challenges", "🥇", 8, "challenges_won", 5),
    _t("winner_10", "Decathlon Victor", "Win 10 challenges", "🏆", 15, "challenges_won", 10),
    _t("winner_15", "Fifteen-Laurel Star", "Win 15 challenges", "🌟", 25, "challenges_won", 15),
    _t("winner_20", "Grand Champion", "Win 20 challenges", "👑", 40, "challenges_won", 20),
    _t("crowd_favorite", "Crowd Favorite", "Get 10 favorites on your responses", "💫", 8, "crowd_favorite", 1),
    _t("social_butterfly", "Social Butterfly", "Rate 5 different challenges", "🦋", 5, "challenges_rated", 5),
    _t("iron_will", "Iron Will", "Respond within 10 seconds of accepting", "⚡", 3, "speed_response", 1),
    # ── Lifetime points milestones (award nothing; they key off lifetime points) ─
    _t("rising_star", "Rising Star", "Earn 50 points over time", "⭐", 0, "lifetime_points", 50),
    _t("improv_adept", "Improv Adept", "Earn 150 points over time", "🎖️", 0, "lifetime_points", 150),
    _t("improv_master", "Improv Master", "Earn 300 points over time", "💎", 0, "lifetime_points", 300),
    # ── Classes attended ─────────────────────────────────────────────────────
    _t("first_class", "Curtain Up", "Attend your very first class", "🎟️", 2, "classes_attended", 1),
    _t("classes_10", "Regular Cast Member", "Attend 10 classes", "📚", 3, "classes_attended", 10),
    _t("classes_25", "Ensemble Backbone", "Attend 25 classes", "🎓", 5, "classes_attended", 25),
    _t("classes_50", "Half-Century Hero", "Attend 50 classes", "🏅", 10, "classes_attended", 50),
    _t("classes_100", "Centurion of the Stage", "Attend 100 classes", "🎗️", 20, "classes_attended", 100),
    # ── Streaks: consecutive sessions of one class; cancelled sessions are skipped ─
    _t("streak_6", "Hot Streak", "Attend 6 sessions of a class in a row", "🕯️", 6, "best_streak", 6),
    _t("streak_9", "On a Roll", "Attend 9 sessions of a class in a row", "🚀", 12, "best_streak", 9),
    _t("streak_12", "Unmissable", "Attend 12 sessions of a class in a row", "☄️", 18, "best_streak", 12),
    _t("streak_14", "Clockwork Cast", "Attend 14 sessions of a class in a row", "🌈", 36, "best_streak", 14),
    _t("iron_attendance", "Iron Attendance", "Miss no class for 3 months", "🛡️", 40, "iron_attendance", 1),
    _t("perfect_attendance", "Perfect Attendance", "Attend every class in a term without missing a single session",
       "📋", 25, "perfect_attendance", 1),
    # ── Showcases ────────────────────────────────────────────────────────────
    _t("opening_night", "Opening Night", "Attend your first showcase", "🌙", 3, "showcases_attended", 1),
    _t("showcase_trio", "Showcase Trio", "Attend 3 sessions in a row in a showcase unit", "🎩", 10,
       "showcase_trio", 1),
    _t("showcases_5", "Showcase Regular", "Attend 5 showcases", "🎤", 5, "showcases_attended", 5),
    _t("showcases_10", "Showcase Headliner", "Attend 10 showcases", "🎺", 10, "showcases_attended", 10),
    _t("showcases_20", "Showcase Legend", "Attend 20 showcases", "🏛️", 20, "showcases_attended", 20),
]

CATALOG_BY_SLUG = {t["slug"]: t for t in TROPHIES}
PREVIOUSLY_EXISTING_SLUGS = frozenset(
    "first_scene first_yes challenge_5 challenge_10 challenge_15 challenge_20 winner_1 winner_5 winner_10 "
    "winner_15 winner_20 rising_star improv_adept improv_master crowd_favorite social_butterfly iron_will "
    "perfect_attendance".split())


# ── Exclusive trophies (Phase 18.4, decided 2026-11-24) ──────────────────────
# One winner per moment, ties broken by earliest timestamp (insert order if equal). A student can win the same
# one many times (once per showcase / challenge / session) and sees a count. Points are paid each time.
# `moment` says what a "moment" is; `trigger` is the student-facing rule.
def _x(slug, name, description, icon, points, moment, trigger):
    return {"slug": slug, "name": name, "description": description, "icon": icon, "points": points,
            "moment": moment, "trigger": trigger, "kind": KIND_EXCLUSIVE}


EXCLUSIVES = [
    _x("early_bird", "Early Bird", "Be the first to sign up for a showcase", "🐦", 5, "showcase", "showcase_signup"),
    _x("first_responder", "First Responder", "Send the first response to a new challenge", "🛎️", 5, "challenge",
       "challenge_response"),
    _x("challenge_champion", "Challenge Champion", "Win a challenge with the most votes", "🏵️", 10, "challenge",
       "challenge_resolved"),
    _x("front_row", "Front Row", "Be the first to check in to a class session", "💺", 5, "session", "self_check_in"),
]
EXCLUSIVE_BY_SLUG = {t["slug"]: t for t in EXCLUSIVES}
