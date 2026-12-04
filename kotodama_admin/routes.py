"""Scrying Pool: The Kotodama master dashboard (KamiSama-only admin interface).

Routes for platform administration: vessel provisioning (Conjure), tenant
management, backup/restore, account creation, suspension, and audit logging.

All routes require KamiSama authentication (@require_kamisama decorator).
"""
import os
import json
import bcrypt
from flask import (
    Blueprint, render_template, request, session,
    redirect, url_for, g, flash, current_app, abort, jsonify
)
from extensions import limiter
from database import fetch_one
from shared_backend.auth.permissions import require_kamisama, get_audit_actor
from shared_backend.services.superuser_service import (
    get_all_tenants, get_tenant_by_slug, get_audit_log,
    log_platform_audit, suspend_tenant, reactivate_tenant,
    summon_vessel_owner, send_owner_password_link, get_vessel_owners, dismiss_vessel_owner,
)
from shared_backend.services.tenant_service import get_tenant_config, update_tenant_config
from vessel_engine.modules._registry import MODULES
from shared_backend.services.familiar_service import (
    get_all_familiars, create_familiar, refresh_familiar_health, delete_familiar,
)
from shared_backend.services.familiar_edit_service import (
    save_uploaded_file, update_familiar_names, reroll_familiar_name,
    regenerate_familiar_avatar, set_familiar_status, update_familiar_custom_domain,
)
from shared_backend.services.familiar_sync_service import sync_familiar_from_git
from vessel_backup_restore import (
    backup_vessel, restore_vessel, clean_vessel,
    list_backups, get_vessel_backup_dir
)

admin_bp = Blueprint('admin', __name__, template_folder='templates')


# ── Authentication ──────────────────────────────────────────────────────────

@admin_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
def login():
    """KamiSama login page and form handler.

    Rate-limited to 10/min. On POST, validates email/password against platform
    admin accounts (role='kotodama_admin'). On success, sets session['person_id']
    and logs audit entry. Redirects to scrying_pool on success.

    Returns:
        Rendered template (GET) or redirect to scrying_pool (POST success)
    """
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
    """Clear session and redirect to login.

    Returns:
        Redirect to admin.login
    """
    session.clear()
    return redirect(url_for('admin.login'))


# ── Scrying Pool Dashboard ──────────────────────────────────────────────────

@admin_bp.route('/')
@require_kamisama
def dashboard():
    """Redirect root to the main Scrying Pool dashboard.

    Returns:
        Redirect to admin.scrying_pool
    """
    return redirect(url_for('admin.scrying_pool'))


@admin_bp.route('/the_scrying_pool')
@require_kamisama
def scrying_pool():
    """Render the main Scrying Pool dashboard: all vessels, configs, audit log.

    Fetches all tenants, decrypts their Runes (configs), and displays them
    alongside a 20-entry audit log in the admin template.

    Returns:
        Rendered base_admin.html with tenants list and audit log
    """
    raw_tenants = get_all_tenants()
    tenants = []
    for t in raw_tenants:
        try:
            config = get_tenant_config(t)
        except Exception:
            config = {}
        tenants.append({**t, '_config': config})
    audit = get_audit_log(limit=20)
    return render_template('base_admin.html', tenants=tenants, audit=audit, section='scrying_pool',
                           modules=MODULES, api_key_fields=API_KEY_FIELDS)


# ── Vessel Provisioning (Conjure) ──────────────────────────────────────────

API_KEY_FIELDS = [
    ('resend_api_key',            'Resend API Key',             'Transactional email sender'),
    ('google_drive_credentials',  'Google Drive Credentials JSON', 'Service-account JSON for automated backups'),
]

# Language switcher: 'auto' (None) shows it when the vessel has 2+ languages; 'on'/'off' force it.
LANG_SWITCH_CHOICES = {'auto': None, 'on': True, '1': True, 'off': False}
CORE_RUNE_KEYS = ('use_multirole_views', 'base_language', 'allow_multilang')
BASE_LANGUAGE_PATTERN = r'^[a-z]{2,3}([_-][a-zA-Z]{2,4})?$'


def _core_runes_from_form(form) -> dict:
    """Read the shared core Runes (multi-role matrix + localisation) from a posted form.

    Args:
        form: request.form carrying the fields of templates/_rune_toggles.html.

    Returns:
        {"use_multirole_views": bool, "base_language": str, "allow_multilang": bool | None (None = auto)}
    """
    import re as _re
    raw_lang = form.get('base_language', '').strip().lower()
    return {
        'use_multirole_views': 'use_multirole_views' in form,
        'base_language': raw_lang if _re.match(BASE_LANGUAGE_PATTERN, raw_lang) else 'en',
        'allow_multilang': LANG_SWITCH_CHOICES.get(form.get('allow_multilang', 'auto').strip().lower()),
    }


def _activate_module(tenant: dict, config: dict, module_id: str) -> dict:
    """Set up one module on an existing vessel: run its migrations, return its default settings.

    Mirrors scripts/enable_module.py so the Runes dialog and the CLI do the same thing.
    Raises if the module is unknown or its migrations fail (the caller keeps it switched off).

    Args:
        tenant: vessel row dict (needs vessel_slug, schema_prefix, vessel_db_path)
        config: the vessel's current Runes (existing keys are never overwritten)
        module_id: registry module id

    Returns:
        DEFAULT_CONFIG entries the vessel's Runes do not have yet (to be merged by the caller).
    """
    import importlib
    from flask import current_app
    module = importlib.import_module(f'vessel_engine.modules.{module_id}')
    if not hasattr(module, 'DEFAULT_CONFIG') or not hasattr(module, 'run_migrations'):
        raise ValueError('module has no DEFAULT_CONFIG or run_migrations')
    # run_migrations() caches DB connections on Flask's request-scoped `g`; a nested app
    # context keeps that cache away from the rest of this request.
    with current_app.app_context():
        module.run_migrations(dict(tenant))
    return {k: v for k, v in module.DEFAULT_CONFIG.items() if k not in config}


@admin_bp.route('/conjure/scan-seed', methods=['POST'])
@require_kamisama
def scan_seed_backup():
    """Tell the Conjure form whether an uploaded .7z contains database files.

    Returns:
        JSON {"ok": bool, "has_database": bool, "files": [names]} (nothing is stored).
    """
    import tempfile
    from vessel_backup_restore import list_database_files
    upload = request.files.get('seed_backup')
    if not upload or not upload.filename.endswith('.7z'):
        return jsonify({'ok': False, 'error': 'Choose a .7z backup.'}), 400
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'scan.7z')
        upload.save(path)
        try:
            files = list_database_files(path)
        except RuntimeError as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({'ok': True, 'has_database': bool(files), 'files': files})


@admin_bp.route('/conjure', methods=['POST'])
@require_kamisama
def conjure_vessel():
    """Provision a new vessel (Conjure), optionally seeding from backup.

    Form params:
    - slug: vessel slug (unique identifier)
    - name: display name
    - subdomain: DNS subdomain
    - archetype: template type (school/dojo/gym/retailer/producer/performing_arts_school)
    - custom_domain: optional custom domain
    - enable_git: checkbox to initialize git submodule
    - force_clean: checkbox to overwrite existing instance folder
    - feature_<module_id>: optional checkboxes for each MODULES entry whose
      "archetypes" list includes the chosen archetype (e.g. feature_shows for
      performing_arts_school); core features are always on regardless of
      what's submitted

    Optional file upload 'seed_backup' (.7z archive) seeds the new vessel
    with data from an existing backup, overwriting archetype template files.

    Returns:
        Redirect to scrying_pool on success; flash error and redirect on failure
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

    # Build the optional-modules feature dict from the submitted checkboxes,
    # scoped to whatever MODULES entries this archetype actually offers (the
    # form's own JS hides rows for other archetypes, but a resubmit with a
    # different archetype than what was shown must not silently enable a
    # module that archetype was never offered — so re-check archetypes here
    # rather than trusting which boxes came through checked).
    # Core features (wealth_tapestry, client_crud) are rendered disabled+checked
    # and never arrive in request.form — force them on explicitly, same
    # convention as inscribe_runes()'s CORE_FEATURES handling.
    CORE_FEATURES = {'wealth_tapestry', 'client_crud'}
    features = {}
    modules_to_migrate = []
    for module_id, meta in MODULES.items():
        if archetype not in meta.get('archetypes', []):
            continue
        if module_id in CORE_FEATURES:
            features[module_id] = True
            continue
        enabled = f'feature_{module_id}' in request.form
        features[module_id] = enabled
        if enabled:
            modules_to_migrate.append(module_id)
    config_overrides = _core_runes_from_form(request.form)
    if features:
        config_overrides['features'] = features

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
            config_overrides=config_overrides,
            modules_to_migrate=modules_to_migrate,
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
                include_data = 'seed_include_data' in request.form  # default OFF: new vessels start with a clean database
                restore_vessel(current_app.root_path, slug, safe_filename, skip_git=True,
                               include_data=include_data)
                seed_note = (f' Files seeded from backup {safe_filename}'
                             f"{' (database included)' if include_data else ' (database NOT imported, starts clean)'}.")
            except Exception as seed_exc:
                flash(f'Vessel {mode} but backup seeding failed: {seed_exc}', 'warning')

        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='conjure_vessel',
            tenant_slug=slug,
            details=(
                f'name={name} archetype={archetype} subdomain={subdomain} '
                f'force_clean={force_clean} seeded={bool(seed_note)} '
                f"modules={','.join(modules_to_migrate) or 'none'}"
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

# ── Vessel Management ──────────────────────────────────────────────────────

@admin_bp.route('/vessels')
@require_kamisama
def vessels():
    """List all vessels with their decrypted configs.

    Returns:
        Rendered tenant_detail.html with all vessels
    """
    tenants = get_all_tenants()
    enriched = []
    for t in tenants:
        try:
            config = get_tenant_config(t)
        except Exception:
            config = {}
        enriched.append({**t, '_config': config})
    return render_template('tenant_detail.html', tenants=enriched, section='vessels', modules=MODULES)


@admin_bp.route('/vessels/<slug>')
@require_kamisama
def vessel_detail(slug):
    """Render detail view for a single vessel (config, owners, audit log).

    Args:
        slug: vessel slug

    Returns:
        Rendered vessel_detail.html or 404 if not found
    """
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
    """Remove a vessel owner and purge their records.

    Form param: person_id (owner to delete)

    Returns:
        Redirect to vessel_detail
    """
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
    """Suspend a vessel (block all access until reactivated).

    Form param: reason (suspension reason)

    Returns:
        Redirect to vessel_detail
    """
    reason = request.form.get('reason', 'Suspended by KamiSama').strip()
    suspend_tenant(slug, reason, g.current_person)
    flash(f'Vessel "{slug}" suspended.', 'warning')
    return redirect(url_for('admin.vessel_detail', slug=slug))


@admin_bp.route('/vessels/<slug>/reactivate', methods=['POST'])
@require_kamisama
def vessel_reactivate(slug):
    """Reactivate a suspended vessel.

    Returns:
        Redirect to vessel_detail
    """
    reactivate_tenant(slug, g.current_person)
    flash(f'Vessel "{slug}" reactivated.', 'success')
    return redirect(url_for('admin.vessel_detail', slug=slug))


# ── Backup & Restore ───────────────────────────────────────────────────────

@admin_bp.route('/vessels/<slug>/backup', methods=['GET', 'POST'])
@require_kamisama
def vessel_backup(slug):
    """Show backup interface or trigger new 7z backup.

    GET: Display list of existing backups and backup button.
    POST: Create new 7z archive of instances/[slug]/ directory.

    Returns:
        Rendered vessel_backup.html (GET) or redirect after backup (POST)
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
    """Show restore interface or restore from a backup file.

    GET: Display list of available backups and file upload form.
    POST: Restore vessel from selected backup (dropdown) or uploaded .7z file.

    Returns:
        Rendered vessel_restore.html (GET) or redirect after restore (POST)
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
    """Redeploy vessel: backup, clean folder, reprovision from archetype.

    Requires confirmation (confirm_redeploy=yes in form). Creates pre-redeploy
    backup and preserves .git history during clean.

    GET: Display confirmation prompt.
    POST: Execute redeploy (backup, clean, reprovision).

    Returns:
        Rendered vessel_redeploy.html (GET) or redirect to vessel_detail (POST)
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


# ── Configuration (Inscribe Runes) ──────────────────────────────────────────

@admin_bp.route('/vessels/<slug>/inscribe', methods=['GET', 'POST'])
@require_kamisama
def inscribe_runes(slug):
    """Edit vessel Runes (encrypted configuration): i18n, API keys, features.

    GET: Display config editor form.
    POST: Merge config updates and persist (re-encrypted).

    Sections: multirole views (Arcana tier), base_language, allow_multilang,
    core/optional features, API keys (Resend, Google Drive).

    Returns:
        Rendered template (GET) or redirect (POST)
    """
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    try:
        config = get_tenant_config(tenant)
    except Exception:
        config = {}

    if request.method == 'POST':
        # Core Runes (multi-role + localisation) are only applied when the form actually carried
        # them (marker field); a form without them keeps the stored values instead of resetting them.
        if 'core_runes_present' in request.form:
            core_runes = _core_runes_from_form(request.form)
        else:
            core_runes = {k: config[k] for k in CORE_RUNE_KEYS if k in config}

        # Core features are permanently active — their checkboxes are disabled
        # in the UI, so browsers never submit them.  Pinning them here ensures
        # a form save never accidentally writes False into the runes.
        CORE_FEATURES = {'wealth_tapestry', 'client_crud'}

        # Rebuild feature flags from checkboxes
        existing_features = config.get('features', {})
        features = {key: (f'feature_{key}' in request.form) for key in existing_features}
        # A module this vessel has no flag for yet may only be switched on if the registry offers it
        # to the vessel's archetype (never trust which boxes the browser happened to submit).
        archetype = tenant.get('elemental_affinity')   # create_tenant() stores the archetype here
        for field in request.form:
            module_id = field[8:]
            if not field.startswith('feature_') or module_id in features:
                continue
            meta = MODULES.get(module_id)
            if meta and archetype in meta.get('archetypes', []) and module_id not in CORE_FEATURES:
                features[module_id] = True

        # Force core features on regardless of form submission state
        for core in CORE_FEATURES:
            features[core] = True

        # Modules switched ON here need their schema and default settings set up first
        # (same steps as scripts/enable_module.py). If that fails the module stays off.
        newly_on = [m for m, on in features.items()
                    if on and not existing_features.get(m) and m not in CORE_FEATURES and m in MODULES]
        module_defaults, enabled_now, failed_modules = {}, [], []
        for module_id in newly_on:
            try:
                module_defaults.update(_activate_module(tenant, config, module_id))
                enabled_now.append(module_id)
            except Exception as exc:
                features[module_id] = False
                failed_modules.append((module_id, str(exc)))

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
            **module_defaults,
            **core_runes,
            'features': features,
            'api_keys': api_keys,
        })
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='inscribe_runes',
            tenant_slug=slug,
            details=(f'core_runes={json.dumps(core_runes)} features={json.dumps(features)} '
                     f'api_keys={list(api_keys.keys())} modules_enabled={enabled_now}'),
            ip_address=request.remote_addr,
        )
        flash(f'Runes inscribed for "{tenant["name"]}".', 'success')
        if enabled_now:
            flash('Modules switched on: ' + ', '.join(enabled_now) + '.', 'success')
        for module_id, reason in failed_modules:
            flash(f'Module "{module_id}" could not be enabled and stays off: {reason[:200]}', 'error')
        return redirect(url_for('admin.scrying_pool'))

    # One Runes editor only: the Scrying Pool dialog. Old links land there with the dialog open.
    return redirect(url_for('admin.scrying_pool', inscribe=slug))


# ── Owner Provisioning ─────────────────────────────────────────────────────

def _vessel_public_origin(tenant: dict) -> str:
    """Public https origin of a vessel: its custom domain when set, else <slug>.<BASE_DOMAIN>.

    The stored `subdomain` can carry a dev suffix (e.g. 'improvazilla.localhost'), which must never
    reach an email, so only its first label is used. Without BASE_DOMAIN (local setups) the stored
    value is used as it is, because a bare label would not resolve.
    """
    import os
    if tenant.get('custom_domain'):
        return f"https://{tenant['custom_domain']}"   # a renamed vessel's public address (2026-12-04)
    stored = tenant.get('subdomain') or tenant.get('vessel_slug') or ''
    base = os.environ.get('BASE_DOMAIN', '').strip()
    return f"https://{stored.split('.')[0]}.{base}" if base else f"https://{stored}"


def _email_setup_link(tenant: dict, email: str, full_name: str, raw_token: str) -> None:
    """Email the owner a one-time set-password link for this vessel."""
    from shared_backend.services.email_service import send_owner_invite
    from shared_backend.services.password_setup import INVITE_TTL_MINUTES, MINUTES_PER_HOUR

    send_owner_invite(
        to_email=email,
        full_name=full_name,
        tenant_name=tenant['name'],
        setup_url=f"{_vessel_public_origin(tenant)}/reset-password/{raw_token}",
        expiry_hours=INVITE_TTL_MINUTES // MINUTES_PER_HOUR,
    )


@admin_bp.route('/vessels/<slug>/summon-owner', methods=['GET', 'POST'])
@require_kamisama
def summon_owner(slug):
    """Provision a first owner account for a vessel.

    Form params: email, full_name.
    POST: create a locked account and email a one-time set-password link.
    No password is generated for, or shown to, KamiSama.

    Returns:
        Rendered summon_owner.html (GET/POST)
    """
    tenant = get_tenant_by_slug(slug)
    if not tenant:
        abort(404)

    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        full_name = request.form.get('full_name', '').strip()
        if not email or not full_name:
            error = 'Email and full name are both required.'
        else:
            try:
                raw_token = summon_vessel_owner(
                    tenant_slug=slug, email=email, full_name=full_name,
                    actor_person=g.current_person,
                )
                if raw_token is None:
                    flash(
                        f'Existing account {email} linked as owner of "{tenant["name"]}". '
                        'They sign in with their existing password.',
                        'success'
                    )
                else:
                    _email_setup_link(tenant, email, full_name, raw_token)
                    flash(
                        f'Owner account created for "{tenant["name"]}". '
                        f'A one-time set-password link was emailed to {email}.',
                        'success'
                    )
            except ValueError as exc:
                error = str(exc)

    return render_template('summon_owner.html', tenant=tenant, error=error, section='vessels')


@admin_bp.route('/vessels/<vessel_slug>/owner/send-password-link', methods=['POST'])
@require_kamisama
def send_owner_link(vessel_slug):
    """Email an existing owner a fresh one-time set-password link.

    Form param: person_id. KamiSama never sees the link or any credential.
    """
    tenant = get_tenant_by_slug(vessel_slug)
    if not tenant:
        abort(404)

    person_id = request.form.get('person_id', '').strip()
    try:
        issued = send_owner_password_link(vessel_slug, person_id, g.current_person)
        _email_setup_link(tenant, issued['email'], issued['full_name'], issued['token'])
        flash(f'Set-password link emailed to {issued["email"]}.', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('admin.vessel_detail', slug=vessel_slug))


# ── Template Forge (Archetype Management) ───────────────────────────────────

@admin_bp.route('/templates')
@require_kamisama
def templates_forge():
    """List all vessel archetypes (seed templates) with metadata and template counts.

    Returns:
        Rendered templates_dashboard.html with archetype list
    """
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
    """Edit archetype metadata (description in config.json).

    Form param: description (archetype description text).

    Returns:
        Redirect to templates_forge on success, 404 if archetype not found
    """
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


# ── Familiars (Independent Webapp Hosting — FAMILIARS.md, Phase 6.5) ───────
# Deliberately separate from Vessel provisioning above: a Familiar has no CMS
# scaffolding, no Runes, no module system. Own section, own summon flow.

@admin_bp.route('/familiars')
@require_kamisama
def familiars():
    """List all Familiars with their names, avatars, and health status.

    Refreshes health_status (folder-existence check, MASTER_PLAN.md 6.5.11) on every load
    before fetching the list, so a deleted folder surfaces as a warning badge here rather
    than silently going stale.

    Returns:
        Rendered familiars_dashboard.html with all Familiars
    """
    refresh_familiar_health()
    return render_template('familiars_dashboard.html', familiars=get_all_familiars(), section='familiars')


@admin_bp.route('/familiars/summon', methods=['POST'])
@require_kamisama
def summon_familiar():
    """Summon (create) a new Familiar.

    Form params:
    - project_name: required — what the app actually is/does
    - familiar_name: optional — overrides the procedurally generated name
    - git_remote_url: optional — import an existing Familiar built and pushed elsewhere
      (e.g. Caelorum) instead of scaffolding a blank one. When set, the folder is left
      empty for a follow-up "Sync from Git" action (or the next boot's automatic sync via
      start.sh) to clone into — see familiar_sync_service.py.
    - custom_domain: optional (2026-08-26 addition) — e.g. "www.masterkoldo.com". Can also
      be attached/changed later via the Edit dialog (familiar_edit() below).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    project_name = request.form.get('project_name', '').strip()
    familiar_name = request.form.get('familiar_name', '').strip()
    git_remote_url = request.form.get('git_remote_url', '').strip()
    custom_domain = request.form.get('custom_domain', '').strip()

    try:
        familiar = create_familiar(
            project_name=project_name,
            familiar_name=familiar_name or None,
            git_remote_url=git_remote_url or None,
            custom_domain=custom_domain or None,
        )
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='summon_familiar',
            tenant_slug=familiar['slug'],
            details=f"familiar_name={familiar['familiar_name']} project_name={familiar['project_name']}"
                    f"{' git_remote_url=' + git_remote_url if git_remote_url else ''}"
                    f"{' custom_domain=' + custom_domain if custom_domain else ''}",
            ip_address=request.remote_addr,
        )
        if git_remote_url:
            flash(
                f'Familiar "{familiar["familiar_name"]} - {familiar["project_name"]}" registered '
                f'at {familiar["subdomain"]}. Use "Sync from Git" to pull its files in.',
                'success'
            )
        else:
            flash(
                f'Familiar "{familiar["familiar_name"]} - {familiar["project_name"]}" summoned '
                f'at {familiar["subdomain"]}.',
                'success'
            )
    except ValueError as exc:
        flash(f'Summoning failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/sync-git', methods=['POST'])
@require_kamisama
def familiar_sync_git(slug):
    """On-demand: clone (first time) or hard-reset a Familiar's folder to match its
    git_remote_url, without waiting for the next full boot/redeploy.

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        outcome = sync_familiar_from_git(slug)
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='familiar_sync_git',
            tenant_slug=slug,
            details=f"commit={outcome['commit']}",
            ip_address=request.remote_addr,
        )
        flash(f'Familiar "{slug}" synced to commit {outcome["commit"][:12]}.', 'success')
    except (ValueError, RuntimeError) as exc:
        flash(f'Sync failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/upload', methods=['POST'])
@require_kamisama
def familiar_upload(slug):
    """Upload an HTML/CSS/JS/asset file into a Familiar's own folder.

    Form: multipart/form-data with a `file` field. Extension allowlist and
    path-traversal protection are enforced in save_uploaded_file() (FAMILIARS.md §1.5).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    uploaded = request.files.get('file')
    if not uploaded or not uploaded.filename:
        flash('No file selected.', 'error')
        return redirect(url_for('admin.familiars'))

    try:
        save_uploaded_file(slug, uploaded.filename, uploaded)
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='familiar_upload',
            tenant_slug=slug,
            details=f'filename={uploaded.filename}',
            ip_address=request.remote_addr,
        )
        flash(f'Uploaded "{uploaded.filename}" to Familiar "{slug}".', 'success')
    except ValueError as exc:
        flash(f'Upload failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/edit', methods=['POST'])
@require_kamisama
def familiar_edit(slug):
    """Edit a Familiar's Familiar Name, Project Name, and/or custom domain.

    Form params:
    - familiar_name, project_name: either or both, blank = unchanged (see
      update_familiar_names()'s "nothing to update" semantics)
    - custom_domain: unlike the two above, this field is applied whenever the form key is
      present at all (2026-08-26 addition) — an explicit blank clears the domain rather
      than meaning "unchanged," since a Familiar's custom domain is one value, not a set
      of independently-optional fields. The Edit dialog template always includes this
      input, so submitting that form is always an explicit choice about the domain.

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        if request.form.get('familiar_name', '').strip() or request.form.get('project_name', '').strip():
            update_familiar_names(
                slug,
                familiar_name=request.form.get('familiar_name', ''),
                project_name=request.form.get('project_name', ''),
            )
        if 'custom_domain' in request.form:
            update_familiar_custom_domain(slug, request.form.get('custom_domain', ''))
        flash(f'Familiar "{slug}" updated.', 'success')
    except ValueError as exc:
        flash(f'Update failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/reroll-name', methods=['POST'])
@require_kamisama
def familiar_reroll_name(slug):
    """Reroll a Familiar's procedurally generated name (reshuffle anytime — 6.5.7).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        familiar = reroll_familiar_name(slug)
        flash(f'Familiar renamed to "{familiar["familiar_name"]}".', 'success')
    except ValueError as exc:
        flash(f'Reroll failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/regenerate-avatar', methods=['POST'])
@require_kamisama
def familiar_regenerate_avatar(slug):
    """Regenerate a Familiar's avatar (reshuffle anytime — 6.5.7).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        regenerate_familiar_avatar(slug)
        flash(f'Avatar regenerated for "{slug}".', 'success')
    except ValueError as exc:
        flash(f'Avatar regeneration failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/deactivate', methods=['POST'])
@require_kamisama
def familiar_deactivate(slug):
    """Suspend a Familiar (soft, reversible — 6.5.7b): stops resolving for visitors.

    Nothing on disk is touched; the dashboard keeps listing it so it can be reactivated.

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        set_familiar_status(slug, 'suspended')
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='familiar_deactivate',
            tenant_slug=slug,
            details='',
            ip_address=request.remote_addr,
        )
        flash(f'Familiar "{slug}" deactivated. It will stop resolving for visitors.', 'success')
    except ValueError as exc:
        flash(f'Deactivation failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/reactivate', methods=['POST'])
@require_kamisama
def familiar_reactivate(slug):
    """Reactivate a previously suspended Familiar (6.5.7b).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        set_familiar_status(slug, 'active')
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='familiar_reactivate',
            tenant_slug=slug,
            details='',
            ip_address=request.remote_addr,
        )
        flash(f'Familiar "{slug}" reactivated.', 'success')
    except ValueError as exc:
        flash(f'Reactivation failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


@admin_bp.route('/familiars/<slug>/delete', methods=['POST'])
@require_kamisama
def familiar_delete(slug):
    """Permanently delete a Familiar: folder, avatar, and registry row (6.5.7b).

    Destructive and irreversible — the dashboard only wires this to a .scrim/.dialog
    confirmation, never a bare button (ENGINE_DESIGN.md's no-native-confirm() rule).

    Returns:
        Redirect to admin.familiars with a flash message
    """
    try:
        delete_familiar(slug)
        log_platform_audit(
            actor_email=get_audit_actor(g.current_person),
            action='familiar_delete',
            tenant_slug=slug,
            details='',
            ip_address=request.remote_addr,
        )
        flash(f'Familiar "{slug}" permanently deleted.', 'success')
    except ValueError as exc:
        flash(f'Delete failed: {exc}', 'error')

    return redirect(url_for('admin.familiars'))


# ── Audit Log ──────────────────────────────────────────────────────────────

@admin_bp.route('/audit')
@require_kamisama
def audit_log():
    """Display platform audit log (optional filter by vessel).

    Query param: vessel (optional vessel slug to filter)

    Returns:
        Rendered audit_log.html with 200 most recent audit entries
    """
    slug = request.args.get('vessel')
    entries = get_audit_log(limit=200, tenant_slug=slug)
    return render_template('audit_log.html', entries=entries, vessel_filter=slug, section='audit_log')
