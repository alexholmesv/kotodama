import os
import json
import bcrypt
from flask import (
    Blueprint, render_template, request, session,
    redirect, url_for, g, flash, current_app, abort
)
from extensions import limiter
from database import fetch_one
from shared_backend.auth.permissions import require_kamisama, get_audit_actor
from shared_backend.services.superuser_service import (
    get_all_tenants, get_tenant_by_slug, get_audit_log,
    log_platform_audit, suspend_tenant, reactivate_tenant,
    summon_vessel_owner, get_vessel_owners, dismiss_vessel_owner,
)
from shared_backend.services.tenant_service import get_tenant_config, update_tenant_config
from vessel_backup_restore import (
    backup_vessel, restore_vessel, clean_vessel,
    list_backups, get_vessel_backup_dir
)

admin_bp = Blueprint('admin', __name__, template_folder='templates')


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@admin_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
def login():
    if session.get('person_id'):
        return redirect(url_for('admin.scrying_pool'))

    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        person = fetch_one(
            "SELECT * FROM persons WHERE email = ? AND role = 'kotodama_admin' AND is_active = 1",
            (email,)
        )
        if person and bcrypt.checkpw(password.encode(), person['password_hash'].encode()):
            session.clear()
            session['person_id'] = person['id']
            session['person_role'] = person['role']
            log_platform_audit(
                actor_email=get_audit_actor(person),
                action="admin_login",
                ip_address=request.remote_addr,
            )
            return redirect(url_for('admin.scrying_pool'))

        error = 'Invalid credentials.'

    return render_template('admin_login.html', error=error)


@admin_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('admin.login'))


# ---------------------------------------------------------------------------
# The Scrying Pool — master grimoire dashboard
# ---------------------------------------------------------------------------

@admin_bp.route('/')
@require_kamisama
def dashboard():
    return redirect(url_for('admin.scrying_pool'))


@admin_bp.route('/the_scrying_pool')
@require_kamisama
def scrying_pool():
    raw_tenants = get_all_tenants()
    tenants = []
    for t in raw_tenants:
        try:
            config = get_tenant_config(t)
        except Exception:
            config = {}
        tenants.append({**t, '_config': config})
    audit = get_audit_log(limit=20)
    return render_template('base_admin.html', tenants=tenants, audit=audit, section='scrying_pool')


# ---------------------------------------------------------------------------
# Conjure — provision a new vessel via the UI
# ---------------------------------------------------------------------------

@admin_bp.route('/conjure', methods=['POST'])
@require_kamisama
def conjure_vessel():
    """Conjure (provision) a new vessel, with optional backup seeding.

    If the instance folder already exists, requires force_clean=True to overwrite.
    This enables safe redeployment of existing vessels.

    Optional: if a .7z file is attached as 'seed_backup', it is saved to
    backups/[slug]/ and extracted over the archetype files after provisioning,
    letting you seed a new vessel from an existing backup rather than a bare template.
    """
    slug = request.form.get('slug', '').strip()
    name = request.form.get('name', '').strip()
    subdomain = request.form.get('subdomain', '').strip()
    archetype = request.form.get('archetype', '').strip()
    custom_domain = request.form.get('custom_domain', '').strip() or None
    enable_git = 'enable_git' in request.form
    force_clean = 'force_clean' in request.form

    if not all([slug, name, subdomain, archetype]):
        flash('Slug, name, subdomain, and archetype are all required.', 'error')
        return redirect(url_for('admin.scrying_pool'))

    # Validate optional seed backup before doing any heavy work
    seed_file = request.files.get('seed_backup')
    has_seed = bool(seed_file and seed_file.filename)
    if has_seed and not seed_file.filename.endswith('.7z'):
        flash('Seed backup must be a .7z archive.', 'error')
        return redirect(url_for('admin.scrying_pool'))

    try:
        from scripts.provision_new_instance import provision
        provision(
            slug=slug,
            name=name,
            subdomain=subdomain,
            archetype=archetype,
            custom_domain=custom_domain,
            enable_git=enable_git,
            force_clean=force_clean,
        )

        mode = "redeployed" if force_clean else "conjured"

        # --- Optional: overwrite archetype files with uploaded backup ---
        seed_note = ''
        if has_seed:
            try:
                from datetime import datetime as _dt
                from vessel_backup_restore import get_vessel_backup_dir, restore_vessel
                timestamp = _dt.now().strftime('%Y%m%d_%H%M%S')
                safe_filename = f'{slug}_seed_{timestamp}.7z'
                vessel_backup_dir = get_vessel_backup_dir(current_app.root_path, slug)
                backup_path = os.path.join(vessel_backup_dir, safe_filename)
                seed_file.save(backup_path)
                restore_vessel(current_app.root_path, slug, safe_filename, skip_git=True)
                seed_note = f' Files seeded from backup {safe_filename}.'
            except Exception as seed_exc:
                flash(f'Vessel {mode} but backup seeding failed: {seed_exc}', 'warning')

        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='conjure_vessel',
            tenant_slug=slug,
            details=(
                f'name={name} archetype={archetype} subdomain={subdomain} '
                f'force_clean={force_clean} seeded={bool(seed_note)}'
            ),
            ip_address=request.remote_addr,
        )
        flash(
            f'Vessel "{name}" ({slug}) has been {mode} and bound to the registry.{seed_note} '
            'Restart the application to load the new instance.',
            'success'
        )
    except FileExistsError:
        flash(
            f'Instance folder already exists for "{slug}". '
            'Click "Redeploy Existing Vessel" to overwrite with a clean template.',
            'warning'
        )
    except (ValueError, FileNotFoundError) as exc:
        flash(f'Conjuring failed: {exc}', 'error')
    except Exception as exc:
        flash(f'Unexpected error during conjuring: {exc}', 'error')

    return redirect(url_for('admin.scrying_pool'))


# ---------------------------------------------------------------------------
# Vessel registry
# ---------------------------------------------------------------------------

@admin_bp.route('/vessels')
@require_kamisama
def vessels():
    tenants = get_all_tenants()
    enriched = []
    for t in tenants:
        try:
            config = get_tenant_config(t)
        except Exception:
            config = {}
        enriched.append({**t, '_config': config})
    return render_template('tenant_detail.html', tenants=enriched, section='vessels')


@admin_bp.route('/vessels/<slug>')
@require_kamisama
def vessel_detail(slug):
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)
    try:
        config = get_tenant_config(tenant)
    except Exception:
        config = {}
    owners = get_vessel_owners(slug)
    audit = get_audit_log(limit=30, tenant_slug=slug)
    return render_template(
        'vessel_detail.html',
        tenant=tenant,
        config=config,
        owners=owners,
        audit=audit,
        section='vessels',
    )


@admin_bp.route('/vessels/<vessel_slug>/owner/delete', methods=['POST'])
@require_kamisama
def dismiss_owner(vessel_slug):
    tenant = get_tenant_by_slug(vessel_slug)
    if not tenant:
        abort(404)

    person_id = request.form.get('person_id', '').strip()
    if not person_id:
        flash('No owner specified.', 'error')
        return redirect(url_for('admin.vessel_detail', slug=vessel_slug))

    try:
        dismiss_vessel_owner(vessel_slug, person_id, g.current_person)
        flash('Vessel owner dismissed and records purged.', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')

    return redirect(url_for('admin.vessel_detail', slug=vessel_slug))


@admin_bp.route('/vessels/<slug>/suspend', methods=['POST'])
@require_kamisama
def vessel_suspend(slug):
    reason = request.form.get('reason', 'Suspended by KamiSama').strip()
    suspend_tenant(slug, reason, g.current_person)
    flash(f'Vessel "{slug}" suspended.', 'warning')
    return redirect(url_for('admin.vessel_detail', slug=slug))


@admin_bp.route('/vessels/<slug>/reactivate', methods=['POST'])
@require_kamisama
def vessel_reactivate(slug):
    reactivate_tenant(slug, g.current_person)
    flash(f'Vessel "{slug}" reactivated.', 'success')
    return redirect(url_for('admin.vessel_detail', slug=slug))


# ---------------------------------------------------------------------------
# Backup & Restore — snapshot and recover vessel state
# ---------------------------------------------------------------------------

@admin_bp.route('/vessels/<slug>/backup', methods=['GET', 'POST'])
@require_kamisama
def vessel_backup(slug):
    """Show backup interface or trigger new backup.

    GET: Display list of existing backups and backup button.
    POST: Create new 7z backup of instances/[slug]/*.
    """
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    project_root = current_app.root_path
    backups = list_backups(project_root, slug)

    if request.method == 'POST':
        try:
            result = backup_vessel(project_root, slug)
            log_platform_audit(
                actor_email=get_audit_actor(g.current_person),
                action='vessel_backup_created',
                tenant_slug=slug,
                details=f'backup_file={result["backup_file"]} size_mb={result["size_mb"]}',
                ip_address=request.remote_addr,
            )
            flash(
                f'Vessel backup created: {result["backup_file"]} ({result["size_mb"]} MB)',
                'success'
            )
        except Exception as exc:
            flash(f'Backup failed: {exc}', 'error')
        return redirect(url_for('admin.vessel_backup', slug=slug))

    return render_template(
        'vessel_backup.html',
        tenant=tenant,
        backups=backups,
        section='vessels',
    )


@admin_bp.route('/vessels/<slug>/restore', methods=['GET', 'POST'])
@require_kamisama
def vessel_restore(slug):
    """Show restore interface or trigger restore from backup.

    GET: Display list of available backups and file upload form.
    POST: Restore vessel from selected backup file (dropdown) or uploaded file (multipart).
    """
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    project_root = current_app.root_path
    backups = list_backups(project_root, slug)

    if request.method == 'POST':
        backup_filename = None

        # Path A: Restore from uploaded file
        if 'uploaded_backup' in request.files:
            uploaded_file = request.files['uploaded_backup']
            if uploaded_file.filename == '':
                flash('No file selected for upload.', 'error')
                return redirect(url_for('admin.vessel_restore', slug=slug))

            if not uploaded_file.filename.endswith('.7z'):
                flash('File must be a .7z backup archive.', 'error')
                return redirect(url_for('admin.vessel_restore', slug=slug))

            try:
                # Save uploaded file to backups/[slug]/ with a timestamped name
                from datetime import datetime
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                safe_filename = f'{slug}_uploaded_{timestamp}.7z'

                vessel_backup_dir = get_vessel_backup_dir(project_root, slug)
                backup_path = os.path.join(vessel_backup_dir, safe_filename)
                uploaded_file.save(backup_path)

                backup_filename = safe_filename
                flash(f'Backup file uploaded: {safe_filename}', 'info')
            except Exception as exc:
                flash(f'File upload failed: {exc}', 'error')
                return redirect(url_for('admin.vessel_restore', slug=slug))

        # Path B: Restore from dropdown selection
        if not backup_filename:
            backup_filename = request.form.get('backup_file', '').strip()

        if not backup_filename:
            flash('No backup file selected or uploaded.', 'error')
            return redirect(url_for('admin.vessel_restore', slug=slug))

        try:
            result = restore_vessel(project_root, slug, backup_filename, skip_git=True)
            log_platform_audit(
                actor_email=get_audit_actor(g.current_person),
                action='vessel_restore_executed',
                tenant_slug=slug,
                details=f'backup_file={backup_filename} files_restored={result.get("files_restored")}',
                ip_address=request.remote_addr,
            )
            flash(
                f'Vessel restored from {backup_filename}. '
                'You may need to restart the application to see changes.',
                'success'
            )
        except Exception as exc:
            flash(f'Restore failed: {exc}', 'error')
        return redirect(url_for('admin.vessel_restore', slug=slug))

    return render_template(
        'vessel_restore.html',
        tenant=tenant,
        backups=backups,
        section='vessels',
    )


@admin_bp.route('/vessels/<slug>/redeploy', methods=['GET', 'POST'])
@require_kamisama
def vessel_redeploy(slug):
    """Show redeploy interface or trigger clean redeploy.

    GET: Display confirmation prompt for redeploy.
    POST: Clean instance folder and reprovision from archetype.
    """
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    project_root = current_app.root_path

    if request.method == 'POST':
        confirm = request.form.get('confirm_redeploy', '').strip().lower()
        if confirm != 'yes':
            flash('Redeploy cancelled (confirmation required).', 'warning')
            return redirect(url_for('admin.vessel_redeploy', slug=slug))

        try:
            # Step 1: Backup current state (optional but recommended)
            try:
                backup_result = backup_vessel(project_root, slug)
                flash(f'Pre-redeploy backup created: {backup_result["backup_file"]}', 'info')
            except Exception as backup_err:
                flash(f'Warning: Backup creation failed ({backup_err}), but continuing with redeploy.', 'warning')

            # Step 2: Clean vessel folder (preserves .git)
            clean_vessel(project_root, slug, preserve_git=True)

            # Step 3: Reprovision from archetype
            from scripts.provision_new_instance import provision
            provision(
                slug=slug,
                name=tenant['name'],
                subdomain=tenant['subdomain'],
                archetype=tenant['business_type'],
                custom_domain=tenant.get('custom_domain'),
                enable_git=True,
                force_clean=False,  # Already cleaned, no need to force
            )

            log_platform_audit(
                actor_email=get_audit_actor(g.current_person),
                action='vessel_redeployed',
                tenant_slug=slug,
                details=f'archetype={tenant["business_type"]}',
                ip_address=request.remote_addr,
            )
            flash(
                f'Vessel "{slug}" redeployed successfully. '
                'Restart the application to load the updated instance.',
                'success'
            )
        except Exception as exc:
            flash(f'Redeploy failed: {exc}', 'error')
        return redirect(url_for('admin.vessel_detail', slug=slug))

    return render_template(
        'vessel_redeploy.html',
        tenant=tenant,
        section='vessels',
    )


# ---------------------------------------------------------------------------
# Inscribe Runes — tenant config editor
# ---------------------------------------------------------------------------

@admin_bp.route('/vessels/<slug>/inscribe', methods=['GET', 'POST'])
@require_kamisama
def inscribe_runes(slug):
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    try:
        config = get_tenant_config(tenant)
    except Exception:
        config = {}

    API_KEY_FIELDS = [
        ('resend_api_key',            'Resend API Key',             'Transactional email sender'),
        ('google_drive_credentials',  'Google Drive Credentials JSON', 'Service-account JSON for automated backups'),
    ]

    if request.method == 'POST':
        use_multirole = 'use_multirole_views' in request.form

        # ── Localisation runes ──────────────────────────────────────────────
        # base_language: BCP-47 code (e.g. 'en', 'es', 'ca'). Defaults to 'en'.
        # allow_multilang: boolean — enables per-session locale switching.
        import re as _re
        raw_lang = request.form.get('base_language', '').strip().lower()
        base_language = raw_lang if _re.match(r'^[a-z]{2,3}([_-][a-zA-Z]{2,4})?$', raw_lang) else 'en'
        allow_multilang = 'allow_multilang' in request.form

        # Core features are permanently active — their checkboxes are disabled
        # in the UI, so browsers never submit them.  Pinning them here ensures
        # a form save never accidentally writes False into the runes.
        CORE_FEATURES = {'wealth_tapestry', 'client_crud'}

        # Rebuild feature flags from checkboxes
        existing_features = config.get('features', {})
        features = {key: (f'feature_{key}' in request.form) for key in existing_features}
        for field in request.form:
            if field.startswith('feature_') and field[8:] not in features:
                features[field[8:]] = True

        # Force core features on regardless of form submission state
        for core in CORE_FEATURES:
            features[core] = True

        # Save API keys — blank keeps existing, "clear" checkbox removes
        existing_keys = config.get('api_keys', {})
        api_keys = dict(existing_keys)
        for field_id, _, _ in API_KEY_FIELDS:
            val = request.form.get(f'api_key_{field_id}', '').strip()
            if val:
                api_keys[field_id] = val
            elif f'api_key_{field_id}_clear' in request.form:
                api_keys.pop(field_id, None)

        # Accept arbitrary custom keys submitted via the "Add key" rows
        custom_names  = request.form.getlist('custom_key_name')
        custom_values = request.form.getlist('custom_key_value')
        for name, value in zip(custom_names, custom_values):
            name  = name.strip().lower().replace(' ', '_').replace('-', '_')
            value = value.strip()
            if name and value:
                api_keys[name] = value

        # Update/clear custom keys already stored (rendered as api_key_{key} inputs)
        known_ids = {f for f, _, _ in API_KEY_FIELDS}
        for key in list(api_keys.keys()):
            if key in known_ids:
                continue
            val = request.form.get(f'api_key_{key}', '').strip()
            if val:
                api_keys[key] = val
            if f'custom_clear_{key}' in request.form:
                api_keys.pop(key, None)

        update_tenant_config(slug, {
            'use_multirole_views': use_multirole,
            'base_language': base_language,
            'allow_multilang': allow_multilang,
            'features': features,
            'api_keys': api_keys,
        })
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='inscribe_runes',
            tenant_slug=slug,
            details=f'multirole={use_multirole} base_language={base_language} allow_multilang={allow_multilang} features={json.dumps(features)} api_keys={list(api_keys.keys())}',
            ip_address=request.remote_addr,
        )
        flash(f'Runes inscribed for "{tenant["name"]}".', 'success')
        return redirect(url_for('admin.inscribe_runes', slug=slug))

    return render_template('inscribe_runes.html',
                           tenant=tenant, config=config,
                           api_key_fields=API_KEY_FIELDS,
                           section='vessels')


# ---------------------------------------------------------------------------
# Summon Owner — provision vessel owner account
# ---------------------------------------------------------------------------

@admin_bp.route('/vessels/<slug>/summon-owner', methods=['GET', 'POST'])
@require_kamisama
def summon_owner(slug):
    from shared_backend.services.email_service import send_owner_invite

    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    temp_password = None
    error = None

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        full_name = request.form.get('full_name', '').strip()

        if not email or not full_name:
            error = 'Email and full name are both required.'
        else:
            try:
                temp_password = summon_vessel_owner(
                    tenant_slug=slug,
                    email=email,
                    full_name=full_name,
                    actor_person=g.current_person,
                )
                send_owner_invite(
                    to_email=email,
                    full_name=full_name,
                    tenant_name=tenant['name'],
                    temp_password=temp_password,
                    login_url=f"https://{tenant['subdomain']}",
                )
                flash(
                    f'Owner account summoned for "{tenant["name"]}". '
                    'Temporary password shown below — copy it now, it will not appear again.',
                    'success'
                )
            except ValueError as exc:
                error = str(exc)

    return render_template(
        'summon_owner.html',
        tenant=tenant,
        temp_password=temp_password,
        error=error,
        section='vessels',
    )


# ---------------------------------------------------------------------------
# Template Forge
# ---------------------------------------------------------------------------

@admin_bp.route('/templates')
@require_kamisama
def templates_forge():
    forge_dir = os.path.join(current_app.root_path, 'templates_forge')
    archetypes = []
    if os.path.isdir(forge_dir):
        for name in sorted(os.listdir(forge_dir)):
            arch_path = os.path.join(forge_dir, name)
            if not os.path.isdir(arch_path):
                continue
            config_path = os.path.join(arch_path, 'config.json')
            meta = {}
            if os.path.exists(config_path):
                with open(config_path) as f:
                    meta = json.load(f)
            template_count = 0
            tmpl_dir = os.path.join(arch_path, 'templates')
            if os.path.isdir(tmpl_dir):
                template_count = len([x for x in os.listdir(tmpl_dir) if x.endswith('.html')])
            archetypes.append({'name': name, 'meta': meta, 'template_count': template_count})
    return render_template('templates_dashboard.html', archetypes=archetypes, section='templates_forge')


@admin_bp.route('/templates/<archetype>/edit', methods=['POST'])
@require_kamisama
def templates_edit(archetype):
    forge_dir = os.path.join(current_app.root_path, 'templates_forge')
    arch_path = os.path.join(forge_dir, archetype)
    if not os.path.isdir(arch_path):
        abort(404)

    config_path = os.path.join(arch_path, 'config.json')
    existing = {}
    if os.path.exists(config_path):
        with open(config_path) as f:
            existing = json.load(f)

    description = request.form.get('description', '').strip()
    if description:
        existing['description'] = description

    with open(config_path, 'w') as f:
        json.dump(existing, f, indent=2)

    log_platform_audit(
        actor_email=get_audit_actor(g.current_person),
        action='edit_archetype',
        details=f'archetype={archetype}',
        ip_address=request.remote_addr,
    )
    flash(f'Archetype "{archetype}" updated.', 'success')
    return redirect(url_for('admin.templates_forge'))


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

@admin_bp.route('/audit')
@require_kamisama
def audit_log():
    slug = request.args.get('vessel')
    entries = get_audit_log(limit=200, tenant_slug=slug)
    return render_template('audit_log.html', entries=entries, vessel_filter=slug, section='audit_log')
