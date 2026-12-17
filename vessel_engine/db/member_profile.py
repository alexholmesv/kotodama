"""vessel_engine/db/member_profile.py — personal details on a member record (Phase 22.2.1, 2026-12-16).

Date of birth, postal address and an emergency contact, stored on `{p}_clients` next to the
existing name, email, phone and bio. Generic: any vessel may show them. Only the member and the
vessel's staff may see them (SECURITY.md, pre-launch checklist: PII shown only to roles that need it).
"""
from datetime import date

from database import execute, fetch_one
from vessel_engine.db._helpers import _db, _ensure_soft_delete_cols, _p

# Column name -> longest accepted value (characters).
PROFILE_FIELDS = {
    'date_of_birth': 10,        # ISO date, YYYY-MM-DD
    'address': 300,
    'emergency_contact': 120,
    'emergency_phone': 40,
}
# Columns that already exist on every clients table and the self-edit form also writes.
BASE_FIELDS = {'full_name': 120, 'phone': 40, 'bio': 2000}
OLDEST_BIRTH_YEAR = 1900


class ProfileError(ValueError):
    """A submitted value is not acceptable. `code` names the problem; the message is English."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def ensure_schema(tenant: dict) -> None:
    """Additive, idempotent: add the personal-detail columns (and the soft-delete ones) the clients table lacks."""
    p, db = _p(tenant), _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_clients')
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_clients)")}
    for column in PROFILE_FIELDS:
        if column not in cols:
            db.execute(f"ALTER TABLE {p}_clients ADD COLUMN {column} TEXT")
    db.commit()


def get_member(tenant: dict, client_id: str) -> dict | None:
    """The member's row (personal-detail columns included), or None."""
    ensure_schema(tenant)
    row = fetch_one(f"SELECT * FROM {_p(tenant)}_clients WHERE id = ? AND deleted_at IS NULL",
                    (client_id,), db=_db(tenant))
    return dict(row) if row else None


def _clean_birth_date(value: str, today: date) -> str:
    """'' or a valid ISO date between OLDEST_BIRTH_YEAR and today."""
    if not value:
        return ''
    try:
        born = date.fromisoformat(value)
    except ValueError as exc:
        raise ProfileError('bad_date', 'Date of birth is not a valid date.') from exc
    if born > today or born.year < OLDEST_BIRTH_YEAR:
        raise ProfileError('bad_date', 'Date of birth is not a valid date.')
    return born.isoformat()


def clean_profile(form: dict, today: date | None = None) -> dict:
    """Validate a self-edit form into column -> value.

    Args:
        form: submitted values (first_name, last_name, phone, bio and PROFILE_FIELDS).
        today: for tests; defaults to today's date.

    Raises:
        ProfileError: a value is too long, the name is empty or the birth date is invalid.
    """
    values = {key: (form.get(key) or '').strip() for key in (*PROFILE_FIELDS, 'phone', 'bio')}
    values['full_name'] = f"{(form.get('first_name') or '').strip()} {(form.get('last_name') or '').strip()}".strip()
    if not values['full_name']:
        raise ProfileError('no_name', 'Please enter your name.')
    for column, limit in {**PROFILE_FIELDS, **BASE_FIELDS}.items():
        if len(values[column]) > limit:
            raise ProfileError('too_long', 'One of the fields is too long.')
    values['date_of_birth'] = _clean_birth_date(values['date_of_birth'], today or date.today())
    return values


def update_member(tenant: dict, client_id: str, values: dict) -> None:
    """Write cleaned values (from clean_profile) to the member's row."""
    ensure_schema(tenant)
    allowed = {k: v for k, v in values.items() if k in PROFILE_FIELDS or k in BASE_FIELDS}
    if not allowed:
        return
    set_clause = ', '.join(f"{column} = ?" for column in allowed)
    execute(f"UPDATE {_p(tenant)}_clients SET {set_clause} WHERE id = ?",
            (*allowed.values(), client_id), db=_db(tenant))
