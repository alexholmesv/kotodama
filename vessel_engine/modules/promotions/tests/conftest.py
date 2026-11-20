import pytest


@pytest.fixture(autouse=True)
def _test_domains_may_draw_freely(monkeypatch):
    """The suite's fake students (@test.local, @testschool.local) draw many times; the weekly limit has its own tests
    (test_weekly.py) that switch this exemption off."""
    from vessel_engine.modules.promotions import redeem
    monkeypatch.setattr(redeem, "TEST_EMAIL_DOMAINS", ("test.local", "testschool.local", "example.com"))
