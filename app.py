import os
from flask import Flask, g, request, redirect, url_for, session
from backup_cron import start_backup_scheduler

from dotenv import load_dotenv
load_dotenv()

from extensions import limiter, babel
from vessel_engine.modules import feature_enabled


def create_app() -> Flask:
    app = Flask(__name__, template_folder='templates', static_folder=None)

    # 2026-10-29 (security hardening): SECRET_KEY used to silently fall back to a
    # hardcoded, publicly-known default if the env var was unset. Since Flask signs
    # session cookies with this key, that default would let anyone forge a valid
    # session (including one claiming to be KamiSama, since require_kamisama only
    # checks session['person_id'] against the persons table — a forged cookie
    # bypasses that check entirely). Matches the existing KOTODAMA_SECRET_RUNES
    # fail-fast pattern below: fail loudly in production rather than degrade quietly.
    # Local/dev keeps a convenience default so `flask run` still works unconfigured.
    _secret_key = os.environ.get('SECRET_KEY', '')
    if not _secret_key:
        if os.environ.get('ENV', 'development') == 'production':
            raise RuntimeError(
                "SECRET_KEY is not set. Refusing to start in production with an "
                "insecure default session-signing key. Set SECRET_KEY in the "
                "environment (see scripts/generate_keys.py for a generator)."
            )
        _secret_key = 'dev_secret_change_me_before_use'
    app.secret_key = _secret_key

    ADMIN_SECRET_PATH = os.environ.get('ADMIN_SECRET_PATH', 'admin')
    app.config['ADMIN_SECRET_PATH'] = ADMIN_SECRET_PATH
    app.config['PLATFORM_DB_PATH'] = os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')
    app.config['INSTANCES_DIR'] = os.environ.get('INSTANCES_DIR', 'instances')
    app.config['KOTODAMA_SECRET_RUNES'] = os.environ.get('KOTODAMA_SECRET_RUNES', '')

    # Platform-level deploy keys (not per-vessel — stored only in .env)
    app.config['RENDER_API_KEY'] = os.environ.get('RENDER_API_KEY', '')
    app.config['RENDER_SERVICE_ID'] = os.environ.get('RENDER_SERVICE_ID', '')

    # ── Development: force-disable ALL Flask/Jinja caching for hot-reload ──
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
    app.jinja_env.auto_reload = True
    app.jinja_env.cache = {}  # disables Jinja bytecode cache entirely

    limiter.init_app(app)

    # -----------------------------------------------------------------------
    # Flask-Babel — multi-tenant i18n
    # locale_selector is called lazily (when get_locale() is first used per
    # request).  Translation directories are updated in before_request so
    # every vessel points at its own instances/<slug>/translations/ folder.
    # -----------------------------------------------------------------------
    def _select_vessel_locale() -> str:
        """Return the active locale string for the current request.

        Logic:
          - No active vessel (admin path) → return None, Babel falls back to 'en'.
          - vessel runes has allow_multilang=False/absent → return base_language.
          - vessel runes has allow_multilang=True → honour session['vessel_locale'],
            falling back to base_language.
        """
        if not g.get('tenant'):
            return None
        try:
            from shared_backend.services.tenant_service import get_tenant_config
            config = get_tenant_config(g.tenant)
        except Exception:
            return 'en'

        base_lang = config.get('base_language') or 'en'
        if not config.get('allow_multilang', False):
            return base_lang

        return session.get('vessel_locale') or base_lang

    babel.init_app(app, locale_selector=_select_vessel_locale, default_locale='en')

    # -----------------------------------------------------------------------
    # Idempotent schema migration: ensure persons table has reset-token columns.
    # Safe to run on every cold start — ALTER TABLE is skipped when cols exist.
    from db_init import (
        migrate_persons_reset_columns,
        migrate_activity_log_all_vessels,
        migrate_familiars_table,
        migrate_familiars_status_column,
        migrate_familiars_git_remote_url,
        migrate_familiars_custom_domain_column,
        migrate_persons_accessibility_mode,
    )
    migrate_persons_reset_columns()
    migrate_activity_log_all_vessels()  # idempotent — creates activity_log on all vessel DBs
    migrate_familiars_table()  # idempotent — creates familiars table (Phase 6.5)
    migrate_familiars_status_column()  # idempotent — adds status column (6.5.7b bugfix)
    migrate_familiars_git_remote_url()  # idempotent — adds git_remote_url column (production hosting)
    migrate_familiars_custom_domain_column()  # idempotent — adds custom_domain column (per-Familiar custom domains)
    migrate_persons_accessibility_mode()  # idempotent — adds accessibility_mode column (Phase 7 ND mode)

    # -----------------------------------------------------------------------
    # Blueprints
    # -----------------------------------------------------------------------
    from kotodama_admin.routes import admin_bp
    app.register_blueprint(admin_bp, url_prefix=f'/{ADMIN_SECRET_PATH}')

    from vessel_engine.routes import vessel_bp
    app.register_blueprint(vessel_bp)

    # -----------------------------------------------------------------------
    # Multi-tenant context middleware
    # Flushes and rebuilds g.tenant on every request from the Host header.
    # Admin path requests bypass tenant resolution entirely.
    # -----------------------------------------------------------------------
    @app.before_request
    def resolve_tenant():
        g.tenant = None
        if request.path.startswith(f'/{ADMIN_SECRET_PATH}'):
            return
        host = request.host.split(':')[0]
        slug = host.split('.')[0]
        from database import fetch_one
        tenant = fetch_one(
            "SELECT * FROM vessels WHERE (vessel_slug = ? OR custom_domain = ?) AND status = 'active'",
            (slug, host)
        )
        if tenant:
            g.tenant = tenant
            from vessel_engine.canonical_host import canonical_host_redirect
            return canonical_host_redirect(tenant, host, request.path,
                                           request.query_string, request.method)

    # -----------------------------------------------------------------------
    # Familiar hosting (FAMILIARS.md, Phase 6.5) — runs after resolve_tenant() so
    # g.tenant is already known. Only serves when no Vessel claimed the host.
    # -----------------------------------------------------------------------
    @app.before_request
    def resolve_familiar():
        if request.path.startswith(f'/{ADMIN_SECRET_PATH}'):
            return None
        from vessel_engine.familiars_bp import resolve_and_serve_familiar
        return resolve_and_serve_familiar()

    # -----------------------------------------------------------------------
    # Per-vessel translation directory
    # Runs after resolve_tenant so g.tenant is already populated.
    # Gunicorn sync workers are single-threaded per process, so mutating
    # the shared _BabelState.translation_directories is race-free here.
    # -----------------------------------------------------------------------
    @app.before_request
    def _update_babel_translation_dir():
        """Point Flask-Babel at this vessel's compiled translations folder."""
        babel_state = app.extensions.get('babel')
        if babel_state is None:
            return
        tenant = g.get('tenant')
        if not tenant:
            # Admin requests: reset to app-level default (empty — no vessel translations)
            babel_state.translation_directories = []
            return
        slug = tenant.get('vessel_slug', '')
        if not slug:
            return
        translations_path = os.path.join(
            app.root_path,
            app.config.get('INSTANCES_DIR', 'instances'),
            slug,
            'translations',
        )
        babel_state.translation_directories = [translations_path]

    # -----------------------------------------------------------------------
    # Security headers on every response
    # -----------------------------------------------------------------------
    @app.after_request
    def apply_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'geolocation=(), microphone=()'
        # Only set HSTS in production (not on localhost)
        if not app.debug:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        return response

    # -----------------------------------------------------------------------
    # Template helpers
    # -----------------------------------------------------------------------
    @app.context_processor
    def inject_url_helpers():
        env = os.environ.get('ENV', 'development')
        port = os.environ.get('PORT', '5004')
        base_domain = os.environ.get('BASE_DOMAIN', 'yourdomain.com')

        def manifest_vessel_url(vessel_subdomain: str) -> str:
            """Return the correct URL for a vessel based on the current environment.

            In development, resolves via lvh.me wildcard (any subdomain → 127.0.0.1).
            In production, builds a clean HTTPS URL against BASE_DOMAIN.
            """
            if not vessel_subdomain:
                return '#'
            slug = vessel_subdomain.split('.')[0]
            if env == 'production':
                return f'https://{slug}.{base_domain}'
            return f'http://{slug}.lvh.me:{port}'

        return {'manifest_vessel_url': manifest_vessel_url}

    # feature_enabled(tenant, feature_id) — exposed to every template so nav
    # partials can gate links by module registry state (see
    # vessel_engine/modules/_registry.py and areas/module-architecture.md in
    # project memory). Usage in templates: {% if feature_enabled(g.tenant, 'shifts') %}
    app.jinja_env.globals['feature_enabled'] = feature_enabled

    # -----------------------------------------------------------------------
    # Teardown: close all SQLite connections for this request
    # -----------------------------------------------------------------------
    @app.teardown_appcontext
    def close_databases(error):
        from database import close_platform_db, close_all_tenant_dbs
        close_platform_db()
        close_all_tenant_dbs()

    # -----------------------------------------------------------------------
    # Root — redirect to vessel login or admin login
    # -----------------------------------------------------------------------
    # -----------------------------------------------------------------------
    # Diagnostic debug-hatch — reveals what's actually loaded in memory
    # -----------------------------------------------------------------------
    @app.route('/debug-env')
    def debug_env():
        """Diagnostic hatch: prove the running process matches disk code.

        Hit ``http://localhost:5004/debug-env`` to see:
          - Which Python file is actually executing
          - Process PID (cross-reference with ``lsof -i :5004``)
          - The file-system mtime of the active profile.html template
          - Whether Jinja caching is disabled
        """
        # 2026-11-16 (13.x security): exposes pid, filesystem paths and git SHA, so it only
        # exists outside production. /health already gives the SHA for release checks.
        if os.environ.get('ENV', 'development') == 'production':
            from flask import abort
            abort(404)

        from datetime import datetime as _dt
        import os as _os, platform as _pf
        import pathlib

        # Resolve the active profile template file on disk
        profile_path = ''
        profile_mtime = ''
        slug = (g.tenant.get('vessel_slug', '') if g.get('tenant') else '')
        if slug:
            candidate = pathlib.Path(
                app.root_path,
                app.config.get('INSTANCES_DIR', 'instances'),
                slug, 'templates', 'profile.html'
            )
            if candidate.is_file():
                profile_path = str(candidate)
                profile_mtime = _dt.fromtimestamp(
                    candidate.stat().st_mtime
                ).strftime('%Y-%m-%dT%H:%M:%S')

        # Expose the deployed git commit SHA so production vs local can be
        # verified at a glance — compare with `git rev-parse HEAD` locally.
        import subprocess as _sp
        try:
            git_sha = _sp.check_output(
                ['git', 'rev-parse', 'HEAD'],
                cwd=app.root_path,
                stderr=_sp.DEVNULL,
                text=True,
            ).strip()
        except Exception:
            git_sha = 'unavailable'

        return {
            'ok':               True,
            'pid':              _os.getpid(),
            'app_file':         _os.path.abspath(__file__),
            'root_path':        app.root_path,
            'instances_dir':    app.config.get('INSTANCES_DIR', 'instances'),
            'debug':            app.debug,
            'templates_auto_reload': app.config.get('TEMPLATES_AUTO_RELOAD'),
            'jinja_auto_reload':     app.jinja_env.auto_reload,
            'jinja_cache_empty':     app.jinja_env.cache == {},
            'git_sha':          git_sha,
            'profile_path':     profile_path,
            'profile_mtime':    profile_mtime,
            'python':           _pf.python_version(),
        }

    # -----------------------------------------------------------------------
    # Static file serving — tenant-aware (fix for MASTER_PLAN item logged
    # 2026-08-19: every vessel template links its CSS via
    # url_for('static', filename='css/tokens.css'), but Flask's *default*
    # static route only ever serves from the app-root static/ folder — which
    # has no css/ directory at all. The real per-vessel CSS lives under
    # instances/<slug>/static/. Flask's built-in static route is disabled
    # above (static_folder=None) so this can register at the SAME endpoint
    # name ('static'), meaning every existing url_for('static', ...) call
    # needs no changes.
    #
    # Resolution order: vessel-specific file (g.tenant, set per-request by
    # resolve_tenant() above, from the Host header) → app-root static/ as
    # fallback, for admin-panel assets (kotodama_admin/, templates_forge/)
    # and engine-level files with no vessel context (e.g. familiar_avatars/,
    # written by vessel_engine/familiars/avatar.py).
    # -----------------------------------------------------------------------
    @app.route('/static/<path:filename>', endpoint='static')
    def serve_static(filename):
        from flask import send_from_directory, abort
        from werkzeug.exceptions import NotFound

        tenant = g.get('tenant')
        if tenant:
            slug = tenant.get('vessel_slug') or tenant.get('slug')
            if slug:
                vessel_static_dir = os.path.join(
                    app.root_path,
                    app.config.get('INSTANCES_DIR', 'instances'),
                    slug, 'static',
                )
                candidate = os.path.join(vessel_static_dir, filename)
                # os.path.isfile also guards traversal here since send_from_directory
                # re-validates the path itself and raises NotFound on escape attempts.
                if os.path.isdir(vessel_static_dir) and os.path.isfile(candidate):
                    return send_from_directory(vessel_static_dir, filename)

        app_static_dir = os.path.join(app.root_path, 'static')
        try:
            return send_from_directory(app_static_dir, filename)
        except NotFound:
            abort(404)

    # -----------------------------------------------------------------------
    # Public health check — returns git SHA for deploy verification.
    # Used by GIT_WORKFLOW.md to confirm production matches latest push.
    # -----------------------------------------------------------------------
    @app.route('/health')
    def health():
        """Minimal public health check. Returns git_sha for deploy verification.

        Compare output against ``git rev-parse --short HEAD`` locally to confirm
        production is running the expected commit.
        """
        import subprocess as _sp
        try:
            git_sha = _sp.check_output(
                ['git', 'rev-parse', 'HEAD'],
                cwd=app.root_path,
                stderr=_sp.DEVNULL,
                text=True,
            ).strip()
        except Exception:
            git_sha = 'unavailable'

        return {'ok': True, 'git_sha': git_sha}

    @app.route('/')
    def index():
        if g.tenant:
            from flask import session as _s
            if _s.get('vessel_person_id') and _s.get('vessel_slug') == g.tenant.get('vessel_slug'):
                return redirect('/dashboard')
            return redirect(url_for('vessel.login'))
        return redirect(url_for('admin.login'))

    # CSRF (MASTER_PLAN 13.1): must register after resolve_tenant so g.tenant is known.
    from shared_backend.utils.csrf_guard import init_csrf
    init_csrf(app)

    return app


app = create_app()

if __name__ == '__main__':
    # Start the background database backup scheduler loop (dev only — not invoked under gunicorn)
    print("Initializing Kotodama Engine Automation Services...")
    start_backup_scheduler()
    app.run(host='0.0.0.0', port=5004, debug=True, use_reloader=False)