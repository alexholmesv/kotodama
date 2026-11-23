"""The catalog is one source of truth: unique slugs and icons, sane points, known metrics."""
from vessel_engine.modules.trophy_scheme import config as cfg
from vessel_engine.modules.trophy_scheme.metrics import METRIC_NAMES


def test_slugs_and_icons_are_unique():
    slugs = [t["slug"] for t in cfg.TROPHIES]
    icons = [t["icon"] for t in cfg.TROPHIES]
    assert len(set(slugs)) == len(slugs)
    assert len(set(icons)) == len(icons), "every trophy needs its own icon"


def test_every_metric_is_computed():
    assert {t["metric"] for t in cfg.TROPHIES} <= set(METRIC_NAMES)


def test_decided_points():
    pts = {t["slug"]: t["points"] for t in cfg.TROPHIES}
    assert (pts["streak_6"], pts["streak_9"], pts["streak_12"], pts["streak_14"]) == (6, 12, 18, 36)
    assert (pts["first_class"], pts["classes_10"], pts["classes_25"], pts["classes_50"], pts["classes_100"]) \
        == (2, 3, 5, 10, 20)
    assert (pts["winner_1"], pts["winner_5"], pts["winner_10"], pts["winner_15"], pts["winner_20"]) \
        == (3, 8, 15, 25, 40)
    assert (pts["challenge_5"], pts["challenge_10"], pts["challenge_15"], pts["challenge_20"]) == (2, 5, 8, 12)
    assert (pts["iron_attendance"], pts["opening_night"], pts["showcase_trio"], pts["perfect_attendance"]) \
        == (40, 3, 10, 25)
    assert (pts["showcases_5"], pts["showcases_10"], pts["showcases_20"]) == (5, 10, 20)
    assert (pts["rising_star"], pts["improv_adept"], pts["improv_master"]) == (0, 0, 0)


def test_all_previous_slugs_kept():
    assert cfg.PREVIOUSLY_EXISTING_SLUGS <= set(cfg.CATALOG_BY_SLUG)
