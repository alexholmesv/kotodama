"""Registered test accounts (TEST_ACCOUNT_EMAILS): draw freely, never take an exclusive trophy."""
import pytest

from vessel_engine import test_accounts as ta


def test_listed_emails_are_recognised_case_insensitively(monkeypatch):
    monkeypatch.setenv("TEST_ACCOUNT_EMAILS", "Owner@Example.org; second@example.org ,")
    assert ta.is_configured_test_email("owner@example.org")
    assert ta.is_configured_test_email("  SECOND@example.org ")
    assert not ta.is_configured_test_email("student@example.org")
    assert not ta.is_configured_test_email("")
    assert not ta.is_configured_test_email(None)


def test_nobody_is_a_test_account_when_the_variable_is_unset(monkeypatch):
    monkeypatch.delenv("TEST_ACCOUNT_EMAILS", raising=False)
    monkeypatch.delenv("KAMISAMA_EMAIL", raising=False)
    assert ta.configured_test_emails() == set(ta.ALWAYS_TEST_EMAILS)
    assert not ta.is_configured_test_email("anyone@example.org")


def test_a_registered_test_account_never_wins_an_exclusive_trophy(monkeypatch):
    import vessel_engine.modules.trophy_scheme.exclusive as ex
    monkeypatch.setattr(ex, "client_is_configured_test", lambda tenant, client_id: True)
    # Returns before touching any table: no slot is consumed and no points are paid.
    assert ex.award_exclusive({}, "front_row", "class1:2026-11-24", "client-1") is None


def test_a_real_student_still_reaches_the_award_code(monkeypatch):
    import vessel_engine.modules.trophy_scheme.exclusive as ex
    monkeypatch.setattr(ex, "client_is_configured_test", lambda tenant, client_id: False)

    class Stop(Exception):
        pass

    def reached(_tenant):
        raise Stop
    monkeypatch.setattr(ex, "ensure_exclusive_schema", reached)
    with pytest.raises(Stop):
        ex.award_exclusive({}, "front_row", "class1:2026-11-24", "client-1")


def test_the_kamisama_owner_login_is_always_a_test_account(monkeypatch):
    monkeypatch.delenv("TEST_ACCOUNT_EMAILS", raising=False)
    monkeypatch.setenv("KAMISAMA_EMAIL", "Boss@School.test")
    assert ta.is_configured_test_email("boss@school.test")


def test_improvazilla_kamisama_login_is_always_a_test_account(monkeypatch):
    monkeypatch.delenv("TEST_ACCOUNT_EMAILS", raising=False)
    monkeypatch.delenv("KAMISAMA_EMAIL", raising=False)
    assert ta.is_configured_test_email("Admin@Improvazilla.com")
