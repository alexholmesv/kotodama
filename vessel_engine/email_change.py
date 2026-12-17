"""Changing a member's email address (Alex, 2026-12-17).

The email is the sign-in name (platform `persons.email`) and also the link between the platform person and the
vessel's member row (`<prefix>_clients.email`). Several vessel tables refer to a person by email too (messages,
trophies, challenges). A change therefore updates all of them together, or none.

Who may change what is decided in the routes:
  * the person themself, after re-entering their password (vessel_engine/routes/settings.py);
  * vessel admin staff (stage manager / manager): students and teachers; the owner: also admin staff
    (vessel_engine/routes/roster.py). Nobody changes an owner's or a platform superadmin's email here.

Refused, with nothing changed:
  * an address already used by another account (on any vessel; persons.email is platform-wide);
  * an account that also belongs to another vessel, since its sign-in there would change too.

After a change both the old and the new address get a notice (`notify_changed`).
"""
import logging
import re

from database import open_platform_db
from vessel_engine.db._helpers import _db, _p

log = logging.getLogger(__name__)

# Refusal codes (the UI turns each into the vessel's own copy).
INVALID, SAME, TAKEN, OTHER_VESSEL, NOT_FOUND = "invalid_email", "same_email", "email_taken", "other_vessel", "not_found"

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Vessel tables whose email columns are history, not a link to the person: left as they were.
_HISTORY_SUFFIXES = ("_log",)


class EmailChangeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def clean(email: str | None) -> str:
    """Trimmed, lower-case address, or raises INVALID."""
    value = (email or "").strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise EmailChangeError(INVALID, "That does not look like an email address.")
    return value


def client_email(tenant: dict, client_id: str) -> str | None:
    row = _db(tenant).execute(f"SELECT email FROM {_p(tenant)}_clients WHERE id = ?", (client_id,)).fetchone()
    return (row[0] or "").strip().lower() if row else None


def identity_types(tenant: dict, email: str) -> list[dict]:
    """This vessel's identities of the person signed in as `email`: [{identity_type, is_owner}]."""
    db = open_platform_db()
    try:
        rows = db.execute(
            "SELECT i.identity_type, i.is_owner FROM identities i JOIN persons p ON p.id = i.person_id "
            "WHERE LOWER(p.email) = LOWER(?) AND i.tenant_slug = ?",
            (email, tenant.get("vessel_slug") or tenant.get("slug"))).fetchall()
        return [{"identity_type": r[0], "is_owner": bool(r[1])} for r in rows]
    finally:
        db.close()


def _email_columns(vdb, prefix: str) -> list[tuple[str, str]]:
    """(table, column) pairs of this vessel that point at a person by email, members table and logs excluded."""
    out = []
    tables = [r[0] for r in vdb.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        if r[0].startswith(f"{prefix}_")]
    for table in tables:
        if table == f"{prefix}_clients" or table.endswith(_HISTORY_SUFFIXES):
            continue
        for col in vdb.execute(f'PRAGMA table_info("{table}")').fetchall():
            name = col[1]
            if name == "email" or name.endswith("_email"):
                out.append((table, name))
    return out


def change_email(tenant: dict, client_id: str, new_email: str) -> dict:
    """Move the member `client_id` to `new_email` everywhere. Raises EmailChangeError, changing nothing.

    Returns {"old": old_email, "new": new_email, "name": full_name}.
    """
    new = clean(new_email)
    prefix, vdb = _p(tenant), _db(tenant)
    row = vdb.execute(f"SELECT email, full_name FROM {prefix}_clients WHERE id = ?", (client_id,)).fetchone()
    if not row:
        raise EmailChangeError(NOT_FOUND, "That person is not on this roster.")
    old, name = (row[0] or "").strip().lower(), row[1] or ""
    if new == old:
        raise EmailChangeError(SAME, "That is already their email.")
    if vdb.execute(f"SELECT 1 FROM {prefix}_clients WHERE LOWER(email) = ? AND id != ?", (new, client_id)).fetchone():
        raise EmailChangeError(TAKEN, "That email is already in use.")

    slug = tenant.get("vessel_slug") or tenant.get("slug")
    pdb = open_platform_db()
    try:
        if pdb.execute("SELECT 1 FROM persons WHERE LOWER(email) = ?", (new,)).fetchone():
            raise EmailChangeError(TAKEN, "That email is already in use.")
        person = pdb.execute("SELECT id FROM persons WHERE LOWER(email) = ?", (old,)).fetchone() if old else None
        if person and pdb.execute("SELECT 1 FROM identities WHERE person_id = ? AND tenant_slug != ?",
                                  (person[0], slug)).fetchone():
            raise EmailChangeError(OTHER_VESSEL, "This account is also used at another school, so its email "
                                                 "can only be changed by Kotodama support.")
        try:
            vdb.execute(f"UPDATE {prefix}_clients SET email = ? WHERE id = ?", (new, client_id))
            if old:
                for table, col in _email_columns(vdb, prefix):
                    vdb.execute(f'UPDATE "{table}" SET "{col}" = ? WHERE LOWER("{col}") = ?', (new, old))
            if person:
                pdb.execute("UPDATE persons SET email = ? WHERE id = ?", (new, person[0]))
                pdb.commit()
            vdb.commit()
        except Exception:
            vdb.rollback()
            pdb.rollback()
            raise
    finally:
        pdb.close()
    return {"old": old, "new": new, "name": name}


SUBJECT = "Your email address was changed"


def _generic_lines(old: str, new: str, by_staff: bool) -> list[str]:
    """Plain wording for a vessel without its own `email_changed.html` (vessels write their own voice there)."""
    who = "Staff changed" if by_staff else "You changed"
    return [f"{who} the email you sign in with from {old} to {new}.",
            f"From now on, sign in with {new}. Your password stays the same.",
            "If you did not expect this, tell the school right away."]


def notify_changed(tenant: dict, change: dict, by_staff: bool, vessel_config: dict | None = None) -> None:
    """Tell the old and the new address. A failed send is logged, never raised (the change already happened).

    The vessel's `email/templates/email_changed.html` gets: brand, student_name, old_email, new_email, by_staff.
    """
    from markupsafe import escape
    from shared_backend.services import email_service
    from shared_backend.services.vessel_email import VesselEmailError, render_vessel_email
    brand = tenant.get("name") or tenant.get("vessel_slug") or "Your School"
    name = change["name"] or "there"
    try:
        html = render_vessel_email(tenant, "email_changed.html", {
            "brand": brand, "student_name": name, "old_email": change["old"], "new_email": change["new"],
            "by_staff": by_staff})
    except VesselEmailError:
        html = "".join(f"<p>{escape(t)}</p>" for t in
                       [f"Hi {name},", *_generic_lines(change["old"], change["new"], by_staff), brand])
    for to in sorted({change["old"], change["new"]} - {""}):
        try:
            if not email_service.send_vessel_email(to, SUBJECT, html, vessel_config):
                log.warning("email_change: notice to %s did not go out", to)
        except Exception:  # noqa: BLE001
            log.exception("email_change: notice to %s failed", to)
