import os
from flask import Flask, g, request, redirect, url_for
from backup_cron import start_backup_scheduler

from dotenv import load_dotenv
load_dotenv()

from extensions import limiter


def create_app() -> Flask:
    app = Flask(__name__, template_folder='templates')

    app.secret_key = os.environ.get('SECRET_KEY', 'dev_secret_change_me_before_use')

    ADMIN_SECRET_PATH = os.environ.get('ADMIN_SECRET_PATH', 'admin')
    app.config['ADMIN_SECRET_PATH'] = ADMIN_SECRET_PATH
    app.config['PLATFORM_DB_PATH'] = os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')
    app.config['INSTANCES_DIR'] = os.environ.get('INSTANCES_DIR', 'instances')
    app.config['KOTODAMA_SECRET_RUNES'] = os.environ.get('KOTODAMA_SECRET_RUNES', '')

    limiter.init_app(app)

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
    @app.route('/')
    def index():
        if g.tenant:
            from flask import session as _s
            if _s.get('vessel_person_id') and _s.get('vessel_slug') == g.tenant.get('vessel_slug'):
                return redirect('/dashboard')
            return redirect(url_for('vessel.login'))
        return redirect(url_for('admin.login'))

    return app


app = create_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5004, debug=True)
if __name__ == '__main__':
    # Start the background database backup scheduler loop
    print("Initializing Kotodama Engine Automation Services...")
    start_backup_scheduler()
    
    # Your existing app runner statement (keeping port 5004 intact)
    app.run(host='0.0.0.0', port=5004, debug=True, use_reloader=False)