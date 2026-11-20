"""Pure promotion validation."""
import pytest

from vessel_engine.modules.promotions import validation as v


def test_title_and_badge_are_required_and_trimmed():
    assert v.clean_title("  Ticket discount ") == "Ticket discount"
    assert v.clean_badge(" 10% OFF ") == "10% OFF"
    for clean in (v.clean_title, v.clean_badge):
        for blank in ("", "   ", None, 5):
            with pytest.raises(v.PromotionError):
                clean(blank)


def test_length_limits():
    with pytest.raises(v.PromotionError):
        v.clean_title("x" * 81)
    with pytest.raises(v.PromotionError):
        v.clean_badge("x" * 25)
    with pytest.raises(v.PromotionError):
        v.clean_description("x" * 301)
    assert v.clean_description(None) == ""


def test_icon_must_be_from_the_picker():
    assert v.clean_icon(" Gift ") == "gift"
    assert v.clean_icon(None) == "ticket"
    with pytest.raises(v.PromotionError):
        v.clean_icon("skull")


@pytest.mark.parametrize("raw,expected", [(10, 10), ("25", 25), (" 7 ", 7)])
def test_cost_accepts_whole_numbers(raw, expected):
    assert v.clean_cost(raw) == expected


@pytest.mark.parametrize("raw", [0, -5, 100001, 2.5, "ten", True, None, "1.5"])
def test_cost_rejects_everything_else(raw):
    with pytest.raises(v.PromotionError):
        v.clean_cost(raw)


def test_limit_types():
    assert v.clean_limit("REPEAT") == "repeat"
    assert v.clean_limit(None) == "once"
    with pytest.raises(v.PromotionError):
        v.clean_limit("sometimes")


def test_stock_blank_means_unlimited():
    assert v.clean_stock(None) is None
    assert v.clean_stock("") is None
    assert v.clean_stock("20") == 20
    for bad in (0, -1, "x", 100001):
        with pytest.raises(v.PromotionError):
            v.clean_stock(bad)
