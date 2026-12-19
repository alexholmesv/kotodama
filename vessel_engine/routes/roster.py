"""vessel_engine/routes/roster.py — Person / roster management routes.

Covers:
  - /students (alias /members, /clients) — roster list
  - /students/new, /students/<id>        — create / edit
  - /trainers, /trainers/new, /trainers/<id>  — gym archetype
  - /performers                          — BigYes SM roster
  - /api/members/bulk-delete             — soft-delete multiple
  - /api/bulk-restore                    — restore within 24 h
  - /api/person/*                        — CRUD, role, active, bulk-upload
  - /api/volunteer/*                     — volunteer pool management
  - /api/class/enroll, /api/classes/unenroll
  - /api/show-types

Note: Shift routes moved to vessel_engine/modules/shifts/routes.py
"""

import bcrypt

from flask import abort, g, jsonify, redirect, request, url_for

from extensions import limiter
from database import fetch_one, get_platform_db, revive_soft_deleted_person
from shared_backend.services.tenant_service import get_tenant_config
from shared_backend.utils.parsers import parse_bulk_upload_file
from vessel_engine.auth import require_vessel_auth, require_owner_access, require_sm_access
from vessel_engine.context import _SUPERADMIN_EMAILS, _build_bigyes_context
from vessel_engine.db import (
    create_client,
    create_trainer,
    get_client,
    get_clients,
    get_clients_as_users,
    get_clients_with_payment_info,
    get_member_payments,
    get_trainers,
    log_action,
    restore_bulk,
    revive_and_overwrite_soft_deleted_client,
    revive_soft_deleted_client,
    soft_delete_members_bulk,
    update_class,
    update_client,
    update_client_extended,
)
from vessel_engine.renderer import render_vessel_template
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor, _can_switch_view, _may_assign_identity
from vessel_engine.staff_roles import ROSTER_TYPES, is_admin_type, is_staff

# ---------------------------------------------------------------------------
# Private helpers (module-scoped)
# ---------------------------------------------------------------------------

def _provision_platform_person(
    tenant: dict, full_name: str, email: str,
    identity_type: str, raw_password: str | None
) -> None:
    """Write persons + identities rows for a newly created vessel member.

    Skips silently when a persons row already exists for the email so the
    function is safe to call re-entrantly (e.g. bulk-upload after individual
    create).

    Args:
        tenant:        Active vessel dict (must contain vessel_slug).
        full_name:     Display name.
        email:         Normalised e-mail (already stripped by the caller).
        identity_type: One of student / teacher / manager (stage_manager in theatre vessels).
        raw_password:  Plaintext passphrase or None (falls back to env var).
    """
    import os
    import uuid
    from datetime import datetime
    from database import open_platform_db as _pdb

    plaintext = (raw_password or '').strip() or os.environ.get(
        'VESSEL_INIT_PASSPHRASE', 'change_me_on_first_login'
    )
    pw_hash = bcrypt.hashpw(plaintext.encode(), bcrypt.gensalt(rounds=12)).decode()

    vessel_slug = tenant.get('vessel_slug') or tenant.get('slug')
    now = datetime.utcnow().isoformat()
    db = _pdb()
    try:
        person_id = str(uuid.uuid4())
        db.execute(
            "INSERT OR IGNORE INTO persons "
            "(id, email, password_hash, full_name, role, is_active, created_at) "
            "VALUES (?, ?, ?, ?, 'tenant_user', 1, ?)",
            (person_id, email.lower(), pw_hash, full_name, now),
        )
        row = db.execute(
            "SELECT id FROM persons WHERE LOWER(email) = LOWER(?)", (email,)
        ).fetchone()
        if not row:
            return
        person_id = row['id']
        db.execute(
            "INSERT OR IGNORE INTO identities "
            "(id, person_id, tenant_slug, identity_type, can_view_finances, is_owner, created_at) "
            "VALUES (?, ?, ?, ?, 0, 0, ?)",
            (str(uuid.uuid4()), person_id, vessel_slug, identity_type, now),
        )
        db.commit()
    finally:
        db.close()


def _bulk_apply_password(email: str | None, raw_password: str) -> None:
    """Hash raw_password and write it to the platform persons row for email.

    Args:
        email:        Vessel member e-mail.
        raw_password: Plaintext passphrase.
    """
    if not email:
        return
    from database import open_platform_db as _pdb
    pw_hash = bcrypt.hashpw(raw_password.encode(), bcrypt.gensalt(rounds=12)).decode()
    db = _pdb()
    try:
        db.execute(
            "UPDATE persons SET password_hash = ? WHERE email = ?",
            (pw_hash, email),
        )
        db.commit()
    finally:
        db.close()


def _bulk_resolve_password(row: dict) -> tuple[str, bool]:
    """Extract the plaintext passphrase for a CSV/JSON upload row.

    Args:
        row: Parsed CSV/JSON row dict.

    Returns:
        (plaintext_password, was_custom) — was_custom is True when the sheet
        supplied an explicit value, which drives the must_change_password flag.
    """
    import os
    raw = (
        row.get('passwords') or row.get('password') or
        row.get('Passwords') or row.get('Password') or ''
    ).strip()
    if raw:
        return raw, True
    fallback = os.environ.get('VESSEL_INIT_PASSPHRASE', 'change_me_on_first_login')
    return fallback, False


def _link_meetup_alias(client_id: str, alias: str, name: str, row: dict, warnings: list) -> dict | None:
    """Link a freshly imported member to their Meetup sign-ups from the sheet's meetup_alias column.

    A blank alias does nothing. An alias another member already holds is refused with a warning
    (two members sharing one alias would split each other's sign-ups).

    Args:
        client_id: the new member's client id.
        alias:     Meetup display name from the sheet.
        name:      member's display name (for the result line).
        row:       the sheet row (echoed in warnings).
        warnings:  list that collects non-fatal problems for the response.

    Returns:
        {"name", "alias", "matched"} when linked (matched = sign-ups attached right away), else None.
    """
    alias = (alias or '').strip()
    if not alias:
        return None
    from vessel_engine.db import _db, _p
    from vessel_engine.db import meetup_attendees as ma
    p, db = _p(g.tenant), _db(g.tenant)
    ma.ensure_schema(db, p)
    key = ma.norm(alias)
    for other_id, other_name, other_alias in db.execute(
            f"SELECT id, full_name, meetup_name FROM {p}_clients "
            f"WHERE id != ? AND meetup_name IS NOT NULL AND TRIM(meetup_name) != ''",
            (client_id,)).fetchall():
        if ma.norm(other_alias) == key:
            warnings.append({"row": row, "reason": f"Meetup alias '{alias}' already belongs to "
                                                   f"{other_name}; not linked"})
            return None
    result = ma.set_alias(db, p, client_id, alias)
    db.commit()
    return {"name": name, "alias": alias, "matched": result["matched"]}


# ---------------------------------------------------------------------------
# Page routes — Clients / Students / Members
# ---------------------------------------------------------------------------

@vessel_bp.route('/students')
@vessel_bp.route('/members')
@vessel_bp.route('/clients')
@require_vessel_auth
def clients():
    """Render the member roster list page (multi-archetype). Staff only: it lists everyone's contact details."""
    if g.tenant.get('elemental_affinity') == 'dojo':
        from vessel_engine.dojo_members import render_members
        return render_members()
    if not is_staff(g.current_identity, getattr(g, 'original_identity_type', None)):
        abort(403)
    archetype = g.tenant['elemental_affinity']
    if archetype == 'gym':
        all_clients = get_clients_with_payment_info(g.tenant, include_inactive=True)
    else:
        all_clients = get_clients(g.tenant, include_inactive=True)
    all_trainers = get_trainers(g.tenant) if archetype == 'gym' else []
    return render_vessel_template(
        'students.html',
        students=all_clients, members=all_clients, all_m=all_clients,
        trainers=all_trainers, active_page='students',
    )


@vessel_bp.route('/students/new', methods=['GET', 'POST'])
@vessel_bp.route('/members/new', methods=['GET', 'POST'])
@vessel_bp.route('/clients/new', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-16: was any signed-in user, students included
def client_new():
    """Create a new member via the form or process a POST submission."""
    from flask import flash
    archetype = g.tenant['elemental_affinity']
    form_template = 'members.html' if archetype == 'dojo' else 'students.html'
    all_trainers = get_trainers(g.tenant) if archetype == 'gym' else []

    if request.method == 'POST':
        full_name  = request.form.get('full_name', '').strip()
        email      = request.form.get('email', '').strip() or None
        phone      = request.form.get('phone', '').strip() or None
        notes      = request.form.get('notes', '').strip() or None
        trainer_id = request.form.get('trainer_id', '').strip() or None

        if not full_name:
            flash('Name is required.', 'error')
        else:
            client_id = None
            if email:
                revived = revive_soft_deleted_client(g.tenant, email)
                if revived:
                    update_client(g.tenant, revived,
                                  full_name=full_name, phone=phone, notes=notes,
                                  trainer_id=trainer_id, is_active=1)
                    client_id = revived
                    revive_soft_deleted_person(email, get_platform_db())

            if not client_id:
                client_id = create_client(g.tenant, full_name, email, phone, notes,
                                          trainer_id=trainer_id)

            if archetype == 'gym':
                monthly_fee = request.form.get('monthly_fee', '').strip() or None
                next_due    = request.form.get('next_payment_due', '').strip() or None
                update_client_extended(g.tenant, client_id,
                                       monthly_fee=float(monthly_fee) if monthly_fee else 0,
                                       next_payment_due=next_due,
                                       payment_status='pending')
            flash(f'Member "{full_name}" enrolled.', 'success')
            return redirect(url_for('vessel.clients'))

    if archetype == 'gym':
        all_clients = get_clients_with_payment_info(g.tenant, include_inactive=True)
    else:
        all_clients = get_clients(g.tenant, include_inactive=True)
    return render_vessel_template(
        form_template,
        students=all_clients, members=all_clients, all_m=all_clients,
        trainers=all_trainers, active_page='students', form_mode='new',
    )


@vessel_bp.route('/students/<client_id>', methods=['GET', 'POST'])
@vessel_bp.route('/members/<client_id>', methods=['GET', 'POST'])
@vessel_bp.route('/clients/<client_id>', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-19: was any signed-in user, students included
def client_edit(client_id):
    """Edit or deactivate an existing member record."""
    from flask import flash
    archetype = g.tenant['elemental_affinity']
    template = 'members.html' if archetype == 'dojo' else 'students.html'
    client = get_client(g.tenant, client_id)
    if not client:
        abort(404)
    all_trainers = get_trainers(g.tenant) if archetype == 'gym' else []

    if request.method == 'POST':
        fields = {
            'full_name': request.form.get('full_name', '').strip(),
            'email':     request.form.get('email', '').strip() or None,
            'phone':     request.form.get('phone', '').strip() or None,
            'notes':     request.form.get('notes', '').strip() or None,
            'trainer_id': request.form.get('trainer_id', '').strip() or None,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        elif 'reactivate' in request.form:
            fields['is_active'] = 1
        if archetype == 'gym':
            mf = request.form.get('monthly_fee', '').strip()
            nd = request.form.get('next_payment_due', '').strip() or None
            ps = request.form.get('payment_status', '').strip()
            if mf:
                fields['monthly_fee'] = float(mf)
            if nd:
                fields['next_payment_due'] = nd
            if ps in ('paid', 'pending', 'overdue'):
                fields['payment_status'] = ps
        if fields['full_name']:
            update_client(g.tenant, client_id, **{
                k: v for k, v in fields.items()
                if k in {'full_name', 'email', 'phone', 'notes', 'trainer_id', 'is_active'}
            })
            update_client_extended(g.tenant, client_id, **{
                k: v for k, v in fields.items()
                if k in {'monthly_fee', 'next_payment_due', 'payment_status', 'is_active'}
            })
            flash('Record updated.', 'success')
        return redirect(url_for('vessel.clients'))

    if archetype == 'gym':
        all_clients     = get_clients_with_payment_info(g.tenant, include_inactive=True)
        member_payments = get_member_payments(g.tenant, client_id=client_id)
    else:
        all_clients     = get_clients(g.tenant, include_inactive=True)
        member_payments = []

    return render_vessel_template(
        template,
        students=all_clients, members=all_clients, all_m=all_clients,
        trainers=all_trainers, active_page='students', form_mode='edit', editing=client,
        member_payments=member_payments,
    )


# ---------------------------------------------------------------------------
# Page routes — Trainers (gym archetype)
# ---------------------------------------------------------------------------

@vessel_bp.route('/trainers')
@require_vessel_auth
def trainers():
    """Render the trainer roster list (gym archetype only)."""
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    return render_vessel_template('trainers.html', trainers=all_trainers, active_page='trainers')


@vessel_bp.route('/trainers/new', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-19: was any signed-in user, students included
def trainer_new():
    """Create a new trainer record."""
    from flask import flash
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        if not full_name:
            flash('Name is required.', 'error')
            return render_vessel_template('trainers.html', trainers=all_trainers,
                                          active_page='trainers', form_mode='new')
        create_trainer(
            g.tenant, full_name,
            email=request.form.get('email', '').strip() or None,
            phone=request.form.get('phone', '').strip() or None,
            bio=request.form.get('bio', '').strip() or None,
        )
        flash(f'Trainer "{full_name}" added.', 'success')
        return redirect(url_for('vessel.trainers'))
    return render_vessel_template('trainers.html', trainers=all_trainers,
                                  active_page='trainers', form_mode='new')


@vessel_bp.route('/trainers/<trainer_id>', methods=['GET', 'POST'])
@require_sm_access   # 2026-12-19: was any signed-in user, students included
def trainer_edit(trainer_id):
    """Edit an existing trainer record."""
    from flask import flash
    trainer = get_client(g.tenant, trainer_id)
    if not trainer:
        abort(404)
    all_trainers = get_trainers(g.tenant, include_inactive=True)
    if request.method == 'POST':
        fields = {
            'full_name': request.form.get('full_name', '').strip(),
            'email':     request.form.get('email', '').strip() or None,
            'phone':     request.form.get('phone', '').strip() or None,
            'bio':       request.form.get('bio', '').strip() or None,
        }
        if 'deactivate' in request.form:
            fields['is_active'] = 0
        if fields['full_name']:
            update_client(g.tenant, trainer_id, **fields)
            flash('Trainer updated.', 'success')
        return redirect(url_for('vessel.trainers'))
    return render_vessel_template('trainers.html', trainers=all_trainers,
                                  active_page='trainers', form_mode='edit', editing=trainer)


# ---------------------------------------------------------------------------
# Page route — Performers (BigYes)
# ---------------------------------------------------------------------------

@vessel_bp.route('/performers')
@require_sm_access
def performers():
    """Render the BigYes performers roster on admin.html."""
    ctx = _build_bigyes_context(
        g.tenant,
        show_roster=True,
        show_section=None,
        active_page='performers',
    )
    return render_vessel_template('admin.html', **ctx)


# ---------------------------------------------------------------------------
# API — Soft delete / restore
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/members/bulk-delete', methods=['POST'])
@require_sm_access
def api_members_bulk_delete():
    """Soft-delete a list of member IDs (restorable within 24 hours).

    Expects JSON: {"ids": ["uuid1", ...]}.
    Superadmin rows are silently excluded.

    Returns:
        JSON {"ok": true, "deleted": N, "skipped": N, "entity_type": "member"}.
    """
    data = request.get_json(silent=True) or {}
    ids = [str(i) for i in data.get('ids', []) if i]
    if not ids:
        return jsonify({"ok": False, "error": "No IDs provided"}), 400

    from vessel_engine.db import _p, _db, _table_exists as _tbl_exists
    from database import fetch_all as _fetch_all
    p, db = _p(g.tenant), _db(g.tenant)
    placeholders = ','.join('?' * len(_SUPERADMIN_EMAILS))
    superadmin_ids = {
        row['id']
        for row in _fetch_all(
            f"SELECT id FROM {p}_clients WHERE email IN ({placeholders})",
            tuple(_SUPERADMIN_EMAILS), db=db
        )
    } if _tbl_exists(db, f'{p}_clients') else set()

    safe_ids = [i for i in ids if i not in superadmin_ids]
    if not safe_ids:
        return jsonify({"ok": False, "error": "Cannot delete the owner accounts."}), 400

    count = soft_delete_members_bulk(g.tenant, safe_ids)
    return jsonify({"ok": True, "deleted": count, "skipped": len(ids) - len(safe_ids),
                    "entity_type": "member"})


@vessel_bp.route('/api/person/delete', methods=['POST'])
@require_sm_access
def api_person_delete():
    """Soft-delete a single member (owners, finance users, stage managers only).

    Args (JSON body):
        person_id (str): Vessel client row id.

    Returns:
        JSON {"ok": true} on success.
    """
    identity   = getattr(g, 'current_identity', None) or {}
    is_owner   = bool(identity.get('is_owner'))
    has_finance = bool(identity.get('can_view_finances'))
    is_sm      = is_admin_type(identity.get('identity_type'))
    if not (is_owner or has_finance or is_sm):
        return jsonify({"ok": False, "error": "Permission denied."}), 403

    data      = request.get_json(silent=True) or {}
    person_id = (data.get('person_id') or data.get('user_id') or '').strip()
    if not person_id:
        return jsonify({"ok": False, "error": "person_id required"}), 400

    from vessel_engine.db import _p, _db
    p, db = _p(g.tenant), _db(g.tenant)
    row = fetch_one(f"SELECT email FROM {p}_clients WHERE id = ?", (person_id,), db=db)
    if row and row.get('email', '') in _SUPERADMIN_EMAILS:
        return jsonify({"ok": False, "error": "Cannot delete the owner account."}), 400

    count = soft_delete_members_bulk(g.tenant, [person_id])
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_deleted',
               f'Soft-deleted member {person_id}', request.remote_addr)
    return jsonify({"ok": True, "deleted": count})


@vessel_bp.route('/api/bulk-restore', methods=['POST'])
@require_sm_access
def api_bulk_restore():
    """Restore soft-deleted members within the 24-hour window.

    Expects JSON: {"ids": [...], "entity_type": "member"}.

    Returns:
        JSON {"ok": true, "restored": N}.
    """
    data        = request.get_json(silent=True) or {}
    ids         = [str(i) for i in data.get('ids', []) if i]
    entity_type = data.get('entity_type', '')
    if not ids or entity_type != 'member':
        return jsonify({"ok": False, "error": "Invalid payload"}), 400
    count = restore_bulk(g.tenant, entity_type, ids)
    return jsonify({"ok": True, "restored": count})


# ---------------------------------------------------------------------------
# API — Volunteer pool
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/volunteer/designate', methods=['POST'])
@require_sm_access
def api_volunteer_designate():
    """Add a member to the volunteer pool.  Stage manager / owner only."""
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can manage the volunteer pool."}), 403
    data = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400
    update_client_extended(g.tenant, student_id, is_volunteer=1)
    return jsonify({"ok": True})


@vessel_bp.route('/api/volunteer/remove', methods=['POST'])
@require_sm_access
def api_volunteer_remove():
    """Remove a member from the volunteer pool.  Stage manager / owner only."""
    if not _can_switch_view(g.current_identity):
        return jsonify({"ok": False, "error": "Only a stage manager can manage the volunteer pool."}), 403
    data = request.get_json(silent=True) or {}
    student_id = (data.get('student_id') or '').strip()
    if not student_id:
        return jsonify({"ok": False, "error": "student_id required"}), 400
    update_client_extended(g.tenant, student_id, is_volunteer=0)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# API — Person CRUD
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/person/create', methods=['POST'])
@require_sm_access
def api_person_create():
    """Create a new vessel member and provision platform auth credentials.

    Writes atomically to three locations:
      1. {prefix}_clients (vessel DB)
      2. persons (platform DB)
      3. identities (platform DB)

    Args (JSON body):
        name (str):     Full display name. Required.
        email (str):    Login e-mail. Required.
        identity (str): student | teacher | manager (or stage_manager). Default: student.
        role_type (str): Patron | Company_Player | Mocatriz | Stage_Manager.
        password (str): Optional initial passphrase.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({"ok": False, "error": "Name is required."}), 400
    email = (data.get('email') or '').strip() or None
    if not email:
        return jsonify({"ok": False, "error": "Email is required to provision login access."}), 400

    raw_pw    = (data.get('password') or '').strip() or None
    identity  = data.get('identity') or 'student'
    role_type = data.get('role_type') or 'Patron'
    if identity not in ROSTER_TYPES:
        identity = 'student'
    if not _may_assign_identity(identity):
        return jsonify({"ok": False, "error": "Only the vessel owner can add an admin."}), 403

    client_id = create_client(g.tenant, full_name=name, email=email)
    update_client_extended(g.tenant, client_id,
                           identity=identity, role_type=role_type, must_change_password=1)

    try:
        _provision_platform_person(g.tenant, name, email, identity, raw_pw)
    except Exception as exc:
        import traceback; traceback.print_exc()
        user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                     if u['id'] == client_id), None)
        return jsonify({"ok": True, "user": user,
                        "warning": f"Member created but platform auth failed: {exc}"})

    user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                 if u['id'] == client_id), None)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_created',
               f'Created member {name} ({email}) as {identity}', request.remote_addr)
    return jsonify({"ok": True, "user": user})


@vessel_bp.route('/api/person/update-details', methods=['POST'])
@require_sm_access
def api_person_update_details():
    """Update name, bio, and (superadmin-only) email for a vessel member.

    Args (JSON body):
        user_id / person_id (str): Vessel client row id.
        name  (str, optional): Display name.
        bio   (str, optional): Short bio.
        email (str, optional): New e-mail — honoured only for superadmin callers.
    """
    data    = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or data.get('person_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400

    caller       = getattr(g, 'current_person', None)
    caller_email = (caller['email'] if caller else '').lower()
    caller_is_sa = caller_email in {e.lower() for e in _SUPERADMIN_EMAILS}

    fields    = {}
    if 'name' in data:
        fields['full_name'] = (data['name'] or '').strip()
    if 'bio' in data:
        fields['bio'] = (data['bio'] or '').strip()

    if fields:
        update_client_extended(g.tenant, user_id, **fields)

    if 'email' in data and caller_is_sa:
        # One shared path for every email change (vessel_engine/email_change.py). The old inline code read the
        # "old" email after overwriting it, so the sign-in address never changed (fixed 2026-12-17).
        from vessel_engine import email_change as ec
        current = ec.client_email(g.tenant, user_id)
        wanted = (data['email'] or '').strip().lower()
        if not wanted:
            return jsonify({"ok": False, "error": "email cannot be empty"}), 400
        if wanted != current:
            try:
                change = ec.change_email(g.tenant, user_id, wanted)
            except ec.EmailChangeError as exc:
                return jsonify({"ok": False, "code": exc.code, "error": exc.message}), 400
            ec.notify_changed(g.tenant, change, by_staff=True, vessel_config=_vessel_config())

    user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                 if u['id'] == user_id), None)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_updated',
               f'Updated details for {user["name"] if user else user_id}', request.remote_addr)
    return jsonify({
        "ok":    True,
        "name":  user['name']  if user else '',
        "bio":   user['bio']   if user else '',
        "email": user['email'] if user else '',
    })


def _vessel_config():
    try:
        return get_tenant_config(g.tenant)
    except Exception:
        return None


def _may_change_email_of(target_identities: list[dict]) -> bool:
    """Admin staff may change students' and teachers' emails; the owner also admin staff's. Never an owner's."""
    from vessel_engine.staff_roles import is_admin_type
    if any(t["is_owner"] for t in target_identities):
        return False
    caller_is_owner = bool((g.current_identity or {}).get('is_owner'))
    return caller_is_owner or not any(is_admin_type(t["identity_type"]) for t in target_identities)


@vessel_bp.route('/api/person/change-email', methods=['POST'])
@limiter.limit("60 per hour")
@require_sm_access
def api_person_change_email():
    """Admin staff change a member's email (their sign-in name). Takes effect at once; the old and the new
    address both get a notice (Alex, 2026-12-17).

    Args (JSON body): person_id (vessel client row id), email (new address).
    Returns: JSON {ok, email} or {ok: false, code, error}.
    """
    from vessel_engine import email_change as ec
    from vessel_engine.context import is_superadmin_email
    data = request.get_json(silent=True) or {}
    client_id = (data.get('person_id') or data.get('user_id') or '').strip()
    current = ec.client_email(g.tenant, client_id) if client_id else None
    if current is None:
        return jsonify({"ok": False, "code": ec.NOT_FOUND, "error": "That person is not on this roster."}), 404
    if is_superadmin_email(g.tenant, current) or not _may_change_email_of(ec.identity_types(g.tenant, current)):
        return jsonify({"ok": False, "code": "not_allowed",
                        "error": "You can change the email of performers and teachers only."}), 403
    try:
        change = ec.change_email(g.tenant, client_id, data.get('email'))
    except ec.EmailChangeError as exc:
        return jsonify({"ok": False, "code": exc.code, "error": exc.message}), 400
    ec.notify_changed(g.tenant, change, by_staff=True, vessel_config=_vessel_config())
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'email_changed',
               f"Changed email of {change['name'] or client_id} from {change['old']} to {change['new']}",
               request.remote_addr)
    return jsonify({"ok": True, "email": change['new']})


@vessel_bp.route('/api/person/set-role', methods=['POST'])
@require_sm_access
def api_person_set_role():
    """Update a member's identity and/or role_type.

    Syncs identity_type in the platform identities table so auth routing
    (stage_manager → /performers) takes effect immediately.

    Args (JSON body):
        user_id / person_id (str).
        identity  (str, optional): student | teacher | manager (or stage_manager).
        role_type (str, optional): Patron | Company_Player | Mocatriz | Stage_Manager.
    """
    data      = request.get_json(silent=True) or {}
    user_id   = (data.get('user_id') or data.get('person_id') or '').strip()
    identity  = (data.get('identity') or '').strip()
    role_type = (data.get('role_type') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400

    fields = {}
    if identity in ROSTER_TYPES:
        fields['identity'] = identity
    if role_type:
        fields['role_type'] = role_type
    if fields:
        update_client_extended(g.tenant, user_id, **fields)

    if identity in ROSTER_TYPES:
        from vessel_engine.db import _p, _db
        p_prefix, vdb = _p(g.tenant), _db(g.tenant)
        email_row     = fetch_one(
            f"SELECT email FROM {p_prefix}_clients WHERE id = ?", (user_id,), db=vdb
        )
        if email_row and email_row.get('email'):
            platform_db = get_platform_db()
            try:
                platform_db.execute(
                    "UPDATE identities SET identity_type = ? "
                    "WHERE tenant_slug = ? AND person_id = ("
                    "  SELECT id FROM persons WHERE LOWER(email) = LOWER(?)"
                    ")",
                    (identity, g.tenant['vessel_slug'], email_row['email'])
                )
                platform_db.commit()
            finally:
                platform_db.close()

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_role_changed',
               f'Set member {user_id} → identity={identity or "—"} role_type={role_type or "—"}',
               request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/set-active', methods=['POST'])
@require_sm_access
def api_person_set_active():
    """Toggle is_active for a vessel member.

    Args (JSON body):
        user_id / person_id (str).
        is_active (bool).
    """
    data      = request.get_json(silent=True) or {}
    user_id   = (data.get('user_id') or data.get('person_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    is_active = 1 if data.get('is_active') else 0
    update_client_extended(g.tenant, user_id, is_active=is_active)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'person_active_changed',
               f'Member {user_id} set is_active={is_active}', request.remote_addr)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/set-financial-access', methods=['POST'])
@require_owner_access
def api_person_set_financial_access():
    """Toggle can_view_finances for a staff member (vessel owners only).

    Args (JSON body):
        user_id (str).
        can_view_finances (bool).
    """
    data    = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    can_view = 1 if data.get('can_view_finances') else 0
    update_client_extended(g.tenant, user_id, can_view_finances=can_view)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/request-password-change', methods=['POST'])
@require_sm_access
def api_person_request_password_change():
    """Flag a member's account for a password change on next login.

    Args (JSON body):
        user_id (str).
    """
    data    = request.get_json(silent=True) or {}
    user_id = (data.get('user_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "user_id required"}), 400
    update_client_extended(g.tenant, user_id, password_change_requested=1)
    return jsonify({"ok": True})


@vessel_bp.route('/api/person/send-reset-link', methods=['POST'])
@limiter.limit("30 per hour")
@require_sm_access
def api_person_send_reset_link():
    """Email a one-time password-reset link to a member's address on file.

    The only way to reset a password on vessels with no public forgot-password
    route (see vessel_engine/password_reset.py). The Stage Manager never sees the
    link or the token: it goes straight to the member's own inbox.

    Args (JSON body):
        person_id / user_id (str): the member's {prefix}_clients id.

    Rules: needs an email on file; owners are never reset here; only an owner may
    reset a Stage Manager (same rule as creating one).
    """
    from vessel_engine.password_reset import MANUAL_RESET_TTL_MINUTES, issue_reset_token, mask_email

    data = request.get_json(silent=True) or {}
    user_id = (data.get('person_id') or data.get('user_id') or '').strip()
    if not user_id:
        return jsonify({"ok": False, "error": "person_id required"}), 400
    client = get_client(g.tenant, user_id)
    if not client:
        return jsonify({"ok": False, "error": "Nobody by that name on this roster."}), 404
    email = (client.get('email') or '').strip()
    if not email:
        return jsonify({"ok": False, "error": "No email on file for this person, so there is nowhere to send the link."}), 400

    person = fetch_one(
        "SELECT id, full_name, email FROM persons "
        "WHERE LOWER(email) = LOWER(?) AND is_active = 1 AND role != 'kotodama_admin'", (email,))
    identity = person and fetch_one(
        "SELECT identity_type FROM identities WHERE person_id = ? AND tenant_slug = ?",
        (person['id'], g.tenant['vessel_slug']))
    if not identity:
        return jsonify({"ok": False, "error": "This person has no login on this vessel yet."}), 404
    kind = identity['identity_type']
    if kind not in ROSTER_TYPES:
        return jsonify({"ok": False, "error": "Owner passwords are not reset from here."}), 403
    if not _may_assign_identity(kind):
        return jsonify({"ok": False, "error": "Only the vessel owner can reset a Stage Manager."}), 403

    raw = issue_reset_token(person['id'], MANUAL_RESET_TTL_MINUTES)
    try:
        vessel_config = get_tenant_config(g.tenant)
    except Exception:
        vessel_config = None
    from vessel_engine.password_reset import send_reset_email
    sent = send_reset_email(g.tenant, person, f"{request.scheme}://{request.host}/reset-password/{raw}",
                            MANUAL_RESET_TTL_MINUTES, vessel_config)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'password_reset_link_sent',
               f'Sent reset link to {person["email"]}', request.remote_addr)
    if not sent:
        from shared_backend.services import email_service
        return jsonify({"ok": False, "error": "The email did not go out. Try again in a moment.",
                        "detail": email_service.last_send_error or ""}), 502
    return jsonify({"ok": True, "sent_to": mask_email(person['email'])})


@vessel_bp.route('/api/person/bulk-upload', methods=['POST'])
@require_sm_access
def api_person_bulk_upload():
    """Process a CSV/XLSX file upload or JSON array of people.

    JSON path:  POST JSON {"people": [{name, email, identity, role_type, password}]}.
    File path:  POST multipart/form-data with ``file`` field (.csv or .xlsx).

    Password handling:
      - passwords column present → hashed and written to persons.password_hash,
        must_change_password = 1 set on the vessel client row.
      - absent → VESSEL_INIT_PASSPHRASE env var used, must_change_password = 1.

    Returns:
        JSON {"ok": true, "created": [...], "skipped": [...]}.
    """
    import sqlite3

    # JSON path (legacy admin-panel upload via JS)
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        rows    = payload.get('people') or []
        created, skipped, warnings, linked = [], [], [], []
        for row in rows:
            name  = (row.get('name') or '').strip()
            if not name:
                skipped.append({"row": row, "reason": "Missing name"}); continue
            email = (row.get('email') or '').strip() or None

            client_id = None
            if email:
                revived = revive_soft_deleted_client(g.tenant, email)
                if revived:
                    client_id = revived
                    revive_soft_deleted_person(email, get_platform_db())

            if not client_id:
                try:
                    client_id = create_client(g.tenant, full_name=name, email=email)
                except sqlite3.IntegrityError:
                    client_id = revive_and_overwrite_soft_deleted_client(
                        g.tenant, email, name,
                        row.get('role_type') or 'Patron',
                        row.get('identity') or 'student',
                    )
                    if client_id:
                        revive_soft_deleted_person(email, get_platform_db())
                    else:
                        skipped.append({"row": row, "reason": f"Email already exists: {email}"}); continue

            update_client_extended(g.tenant, client_id,
                                   full_name=name,
                                   identity=row.get('identity') or 'student',
                                   role_type=row.get('role_type') or 'Patron',
                                   is_active=1, must_change_password=1)
            raw_pw, _ = _bulk_resolve_password(row)
            _bulk_apply_password(email, raw_pw)
            hit = _link_meetup_alias(client_id, row.get('meetup_alias'), name, row, warnings)
            if hit:
                linked.append(hit)
            user = next((u for u in get_clients_as_users(g.tenant, include_inactive=True)
                         if u['id'] == client_id), {"id": client_id, "name": name})
            created.append(user)
        return jsonify({"ok": True, "created": created, "skipped": skipped,
                        "warnings": warnings, "meetup_linked": linked})

    # File upload path
    f = request.files.get('file')
    if not f:
        return jsonify({"ok": False, "error": "No file provided."}), 400
    filename = (f.filename or '').lower()
    if not (filename.endswith('.csv') or filename.endswith('.xlsx')):
        return jsonify({"ok": False, "error": "Unsupported file type. Upload a .csv or .xlsx file."}), 400

    created, skipped, warnings, linked = [], [], [], []
    try:
        rows = list(parse_bulk_upload_file(f))
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Could not parse file: {exc}"}), 400

    # {prefix}_clients has no UNIQUE(email) in practice, so the IntegrityError rescue
    # below never fires: re-importing a sheet duplicated everyone. Check explicitly
    # (active + inactive, case-insensitive), and track emails added during this run.
    seen_emails = {(u.get('email') or '').lower()
                   for u in get_clients_as_users(g.tenant, include_inactive=True)}

    for row in rows:
        name  = row['name']
        email = row['email'] or None
        if not name:
            skipped.append({"row": row, "reason": "Missing name"}); continue
        if not email:
            skipped.append({"row": row, "reason": "Missing email (needed for login)"}); continue
        if row['identity'] not in ROSTER_TYPES:
            skipped.append({"row": row, "reason": f"Unknown identity '{row['identity']}' "
                                                  "(use student, teacher or manager)"}); continue

        if not _may_assign_identity(row['identity']):
            skipped.append({"row": row, "reason": "Only the vessel owner can add an admin"}); continue

        if email.lower() in seen_emails:
            skipped.append({"row": row, "reason": f"Email already exists: {email}"}); continue
        seen_emails.add(email.lower())

        client_id = None
        if email:
            revived = revive_soft_deleted_client(g.tenant, email)
            if revived:
                client_id = revived
                revive_soft_deleted_person(email, get_platform_db())

        if not client_id:
            try:
                client_id = create_client(g.tenant, full_name=name, email=email)
            except sqlite3.IntegrityError:
                if email:
                    client_id = revive_and_overwrite_soft_deleted_client(
                        g.tenant, email, name, row['role_type'], row['identity'],
                    )
                    if client_id:
                        revive_soft_deleted_person(email, get_platform_db())
                if not client_id:
                    skipped.append({"row": row, "reason": f"Email already exists: {email}"}); continue

        update_client_extended(g.tenant, client_id,
                               full_name=name, role_type=row['role_type'],
                               identity=row['identity'], is_active=1, must_change_password=1)
        raw_pw, _ = _bulk_resolve_password(row)
        # 2026-11-09: file imports never created platform logins, so imported
        # people could not sign in. Provision persons+identities first
        # (INSERT OR IGNORE), then apply the password hash.
        try:
            _provision_platform_person(g.tenant, name, email, row['identity'], raw_pw)
        except Exception as exc:
            warnings.append({"row": row, "reason": f"Login provisioning failed: {exc}"})
        _bulk_apply_password(email, raw_pw)
        hit = _link_meetup_alias(client_id, row.get('meetup_alias'), name, row, warnings)
        if hit:
            linked.append(hit)
        user = next(
            (u for u in get_clients_as_users(g.tenant, include_inactive=True)
             if u['id'] == client_id),
            {"id": client_id, "name": name},
        )
        created.append(user)

    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'roster_imported',
               f'Imported {len(created)} members, skipped {len(skipped)}, '
               f'Meetup aliases linked {len(linked)}', request.remote_addr)
    return jsonify({"ok": True, "created": created, "skipped": skipped, "warnings": warnings,
                    "meetup_linked": linked})


# ---------------------------------------------------------------------------
# API — Class enrollment / unenrollment
# ---------------------------------------------------------------------------

@vessel_bp.route('/api/class/enroll', methods=['POST'])
@require_sm_access
def api_class_enroll():
    """Enroll a student in a class.

    Args (JSON body):
        class_id (str).
        student_id (str).
    """
    from vessel_engine.db import _p, _db, _table_exists, fetch_one as _f1, execute as _ex
    import uuid as _uuid

    data       = request.get_json(silent=True) or {}
    class_id   = (data.get('class_id') or '').strip()
    student_id = (data.get('student_id') or '').strip()
    if not class_id or not student_id:
        return jsonify({"ok": False, "error": "class_id and student_id required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    tbl   = f'{p}_enrollments'
    if not _table_exists(db, tbl):
        return jsonify({"ok": False, "error": "Enrollments table not available"}), 500
    if _f1(f"SELECT id FROM {tbl} WHERE client_id = ? AND class_id = ?",
            (student_id, class_id), db=db):
        return jsonify({"ok": True, "already_enrolled": True})
    _ex(f"INSERT INTO {tbl} (id, client_id, class_id) VALUES (?, ?, ?)",
        (str(_uuid.uuid4()), student_id, class_id), db=db)
    cls         = _f1(f"SELECT name FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    class_title = cls['name'] if cls else class_id
    ae, an, ar  = _actor()
    log_action(g.tenant, ae, an, ar, 'class_enrolled',
               f'Enrolled member {student_id} in "{class_title}"', request.remote_addr)
    return jsonify({"ok": True, "class_title": class_title})


@vessel_bp.route('/api/classes/unenroll', methods=['POST'])
@require_sm_access
def api_classes_unenroll():
    """Remove a student from a class enrollment.

    Args (JSON body):
        user_id (str).
        class_id (str).
    """
    from vessel_engine.db import _p, _db, execute as _vexec, fetch_one as _f1

    data     = request.get_json(silent=True) or {}
    user_id  = (data.get('user_id') or '').strip()
    class_id = (data.get('class_id') or '').strip()
    if not user_id or not class_id:
        return jsonify({"ok": False, "error": "user_id and class_id required"}), 400

    p, db = _p(g.tenant), _db(g.tenant)
    cls   = _f1(f"SELECT name FROM {p}_classes WHERE id = ?", (class_id,), db=db)
    _vexec(f"DELETE FROM {p}_enrollments WHERE client_id = ? AND class_id = ?",
           (user_id, class_id), db=db)
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, 'class_unenrolled',
               f'Removed member {user_id} from "{cls["name"] if cls else class_id}"',
               request.remote_addr)
    return jsonify({"ok": True, "warnings": []})
