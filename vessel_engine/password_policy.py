"""Password policy shared by every vessel (Phase 18.1, 2026-11-23).

One place for the rules, so login, the forced-change modal, the voluntary change
endpoint and the reset-link flow can never drift apart:

* ``DEFAULT_PASSWORD`` is the house password seeded on new accounts. It is matched
  case-insensitively (``yesand123``, ``YesAnd123``, ``YESAND123`` all count).
* A login that succeeds *with* the default password raises the account's
  ``must_change_password`` flag, so the blocking modal appears on every page until the
  member sets their own password.
* A new password must be at least ``MIN_LENGTH`` characters, mix letters and digits, and
  must not be the default password in any casing.
* Accounts on ``TEST_EMAIL_DOMAINS`` (``@example.com``) are exempt: QA seeds use the
  default password on purpose and must keep working.

Pure functions, no database access, no Flask imports.
"""
from __future__ import annotations

from typing import Optional

DEFAULT_PASSWORD = "yesand123"
MIN_LENGTH = 8
# Same domains the promotions module treats as test accounts (kept separate on purpose:
# the engine must not import a vessel module).
TEST_EMAIL_DOMAINS = ("example.com",)


class PasswordPolicyError(ValueError):
    """Raised by callers that prefer exceptions; ``.code`` is stable for the UI."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def is_default_password(plain: Optional[str]) -> bool:
    """True when ``plain`` is the house password in any casing."""
    return (plain or "").strip().casefold() == DEFAULT_PASSWORD


def is_exempt_email(email: Optional[str]) -> bool:
    """True for test accounts that are allowed to keep the default password."""
    addr = (email or "").strip().lower()
    return any(addr.endswith("@" + domain) for domain in TEST_EMAIL_DOMAINS)


def needs_forced_change(plain: Optional[str], email: Optional[str]) -> bool:
    """Should logging in with ``plain`` force a password change for ``email``?"""
    return is_default_password(plain) and not is_exempt_email(email)


def check_new_password(plain: Optional[str]) -> Optional[tuple[str, str]]:
    """Validate a proposed new password.

    Returns ``None`` when it is acceptable, else ``(code, message)`` where ``code`` is one
    of ``too_short``, ``needs_mix`` or ``is_default``. Order matters: the default-password
    check comes first because ``yesand123`` is long enough and has letters and digits.
    """
    pw = (plain or "").strip()
    if is_default_password(pw):
        return ("is_default", "That is the house password, and everyone knows it. Pick one only you know.")
    if len(pw) < MIN_LENGTH:
        return ("too_short", f"Password must be at least {MIN_LENGTH} characters.")
    if not (any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)):
        return ("needs_mix", "Password must mix letters and numbers, like a good ensemble.")
    return None


def validate_new_password(plain: Optional[str]) -> None:
    """Raise :class:`PasswordPolicyError` if ``plain`` breaks the policy."""
    problem = check_new_password(plain)
    if problem:
        raise PasswordPolicyError(*problem)
