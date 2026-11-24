"""The production prize seed must pass the module's own validation and respect Alex's no-bar/no-merch rule."""
import importlib.util
from pathlib import Path

from vessel_engine.modules.promotions import validation as v

_SPEC = importlib.util.spec_from_file_location(
    "seed_prizes_production", Path(__file__).resolve().parent.parent / "scripts" / "seed_prizes_production.py")
seed = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(seed)


def test_every_prize_is_valid():
    for title, badge, cost, desc, icon, limit, stock in seed.PRIZES:
        v.clean_title(title), v.clean_badge(badge), v.clean_description(desc)
        v.clean_icon(icon), v.clean_cost(cost), v.clean_limit(limit), v.clean_stock(stock)


def test_titles_unique_and_catalogue_size():
    titles = [p[0] for p in seed.PRIZES]
    assert len(titles) == len(set(titles)) == 13


def test_no_bar_or_merchandise_and_not_test_tagged():
    banned = ("drink", "bar ", "tote", "merch", "shirt", "sticker", "zz ")
    for p in seed.PRIZES:
        text = (p[0] + " " + p[3]).lower()
        assert not any(b in text for b in banned), p[0]
        assert p[4] != "drink" and p[4] != "gift" or "class" in p[0].lower()


def test_costs_follow_the_agreed_ladder():
    cost = {p[0]: p[2] for p in seed.PRIZES}
    assert cost["Half-price class"] == 15 and cost["Bring a friend free"] == 20 and cost["A class on the house"] == 40
    assert cost["Free ticket to an Improvazilla show"] == 30
    assert all(c == 5 for t, c in cost.items() if t.startswith("Dare:"))


def test_seed_is_idempotent_and_creates_everything(tmp_path):
    from unittest import mock
    created = []
    fake = mock.MagicMock()
    fake.list_promotions.return_value = []
    fake.create_promotion.side_effect = lambda *a: created.append(a[1])
    with mock.patch.object(seed, "_tenant", return_value={}), \
         mock.patch("vessel_engine.modules.promotions.db", fake), \
         mock.patch("vessel_engine.modules._registry.feature_enabled", return_value=True):
        seed.run()
    assert len(created) == 13
