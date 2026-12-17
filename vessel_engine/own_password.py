"""vessel_engine/own_password.py — a signed-in person changes their own password.

Shared by the JSON endpoint (`/api/profile/change-password`) and vessel pages with their own form
(DojoDesk's `/profile/password`), so both apply the same checks and side effects.
"""
import bcrypt

from database import open_platform_db
from vessel_engine.password_policy import check_new_password

BCRYPT_ROUNDS = 12
MISSING = ('missing', 'Both current and new password are required.')
WRONG_CURRENT = ('wrong_current', 'Current password is incorrect.')


def change_own_password(tenant: dict, person: dict, current: str, new: str) -> tuple[str, str] | None:
    """Check the current password and the policy, then store the new hash.

    Args:
        tenant: the vessel (its clients table loses a pending forced-change flag).
        person: the signed-in platform person (id, email, password_hash).
        current: the password they typed as current.
        new: the new password.

    Returns:
        None on success, else (code, English message) — codes: missing, wrong_current, and
        the password policy's too_short / needs_mix / is_default.
    """
    new = (new or '').strip()
    if not current or not new:
        return MISSING
    problem = check_new_password(new)
    if problem:
        return problem
    if not bcrypt.checkpw(current.encode(), person['password_hash'].encode()):
        return WRONG_CURRENT
    new_hash = bcrypt.hashpw(new.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()
    db = open_platform_db()
    try:
        db.execute("UPDATE persons SET password_hash = ? WHERE id = ?", (new_hash, person['id']))
        db.commit()
    finally:
        db.close()
    _clear_forced_change(tenant, person['email'])
    return None


def _clear_forced_change(tenant: dict, email: str) -> None:
    """A real password was just chosen, so a pending forced-change flag is satisfied."""
    from vessel_engine.db import _db, _p, execute
    try:
        execute(f"UPDATE {_p(tenant)}_clients SET must_change_password = 0 WHERE email = ?",
                (email,), db=_db(tenant))
    except Exception as exc:   # vessel without a clients table: nothing to clear
        import logging
        logging.getLogger(__name__).info("forced-change flag not cleared for %s: %s", tenant.get('vessel_slug'), exc)
