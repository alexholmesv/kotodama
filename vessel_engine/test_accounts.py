"""Explicitly registered test accounts (real addresses that belong to staff, never to real students).

The owner login in the KAMISAMA_EMAIL environment variable is always a test account. ``TEST_ACCOUNT_EMAILS``
(comma-separated) can add more. Such an account behaves like a normal student except that
  * it may use the Prize Draw as often as it likes (no weekly limit), and
  * it can never take an exclusive trophy (Front Row, Early Bird, ...), so it cannot use up the one winner
    slot that belongs to a real student.
Open trophies and points work as usual, so the account can show every screen.
"""
import os

from vessel_engine.db._helpers import _db, _p


def configured_test_emails() -> set[str]:
    """Lower-cased addresses listed in TEST_ACCOUNT_EMAILS (comma or semicolon separated)."""
    raw = os.environ.get("TEST_ACCOUNT_EMAILS", "") + "," + os.environ.get("KAMISAMA_EMAIL", "")
    return {e.strip().lower() for e in raw.replace(";", ",").split(",") if e.strip()}


def is_configured_test_email(email: str | None) -> bool:
    """True when `email` is one of the explicitly registered test accounts."""
    addr = (email or "").strip().lower()
    return bool(addr) and addr in configured_test_emails()


def client_is_configured_test(tenant: dict, client_id: str) -> bool:
    """True when the member's email is a registered test account."""
    row = _db(tenant).execute(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()
    return is_configured_test_email(row[0] if row else "")
