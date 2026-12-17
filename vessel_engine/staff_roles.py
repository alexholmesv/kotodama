"""vessel_engine/staff_roles.py — the engine's staff roles, in one place (Phase 22.2.0c, 2026-12-16).

Kotodama is vessel-agnostic, so the engine's admin staff role is the generic ``manager``.
``stage_manager`` is the same role under the name the theatre vessels already store
(BigYes, ImprovazApp); it is accepted everywhere ``manager`` is, and is never written
into a vessel that does not already use it. Each vessel shows the role under its own label
(DojoDesk: "Admin").

Every engine check for "is this person admin staff?" goes through this module, so a new
vessel never needs a theatre word to get staff rights.
"""
MANAGER = "manager"
LEGACY_MANAGER = "stage_manager"   # theatre vessels' stored name for the same role

ADMIN_TYPES = frozenset({MANAGER, LEGACY_MANAGER})
MEMBER_TYPES = ("student", "teacher")
ROSTER_TYPES = frozenset(MEMBER_TYPES) | ADMIN_TYPES   # identities a roster row may have


def is_admin_type(identity_type) -> bool:
    """True when this identity type is the admin staff role (``manager`` or its theatre name)."""
    return (identity_type or "").strip().lower() in ADMIN_TYPES


def is_admin(identity, original_type=None) -> bool:
    """True for the vessel owner or admin staff.

    ``original_type`` is the real identity type before a role preview (``g.original_identity_type``);
    pass it so an owner or manager previewing the student view keeps their rights.
    """
    identity = identity or {}
    real = original_type if original_type is not None else identity.get("identity_type")
    return bool(identity.get("is_owner")) or is_admin_type(real)


TEACHING_TYPES = frozenset({"teacher", "trainer"})


def is_staff(identity, original_type=None) -> bool:
    """True for owners, admin staff and teaching staff (teacher / trainer): people who may see the whole roster."""
    identity = identity or {}
    real = original_type if original_type is not None else identity.get("identity_type")
    return is_admin(identity, real) or (real or "").strip().lower() in TEACHING_TYPES


def admin_identity(tenant: dict) -> str:
    """The admin identity to write into this vessel's roster: ``stage_manager`` only where it is already used."""
    from vessel_engine.db._helpers import _db, _p   # here, not at the top: vessel_engine.db imports this module
    db, p = _db(tenant), _p(tenant)
    row = db.execute(f"SELECT 1 FROM {p}_clients WHERE identity = ? LIMIT 1", (LEGACY_MANAGER,)).fetchone()
    return LEGACY_MANAGER if row else MANAGER
