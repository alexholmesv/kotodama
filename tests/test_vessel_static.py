"""
Regression coverage for the vessel static-file bug found 2026-08-19: every vessel template
links its CSS via url_for('static', filename='css/...'), but Flask's *default* static route
only ever serves app.root_path/static/ — which has no css/ directory. The real per-vessel CSS
lives under instances/<slug>/static/. Fixed in app.py by disabling the built-in static route
(static_folder=None) and registering a tenant-aware replacement at the same 'static' endpoint.
"""
import os

import pytest


class TestVesselStaticServing:
    def _write_vessel_css(self, seeded_platform, slug, contents=b'.by-test{color:red}'):
        instances_dir = str(seeded_platform / 'instances')
        css_dir = os.path.join(instances_dir, slug, 'static', 'css')
        os.makedirs(css_dir, exist_ok=True)
        with open(os.path.join(css_dir, 'tokens.css'), 'wb') as f:
            f.write(contents)

    def test_vessel_specific_css_served_from_instance_static_dir(self, client, provisioned_vessel, seeded_platform):
        """The bug: this used to 404 because Flask only ever looked in app-root static/."""
        tenant, _ = provisioned_vessel
        self._write_vessel_css(seeded_platform, tenant['vessel_slug'])

        r = client.get('/static/css/tokens.css', headers={'Host': 'testschool.localhost'})
        assert r.status_code == 200
        assert r.data == b'.by-test{color:red}'

    def test_missing_vessel_css_falls_back_to_app_root_static_and_404s_if_absent(
        self, client, provisioned_vessel
    ):
        """No file in instances/<slug>/static/ — must not 500, must 404 cleanly (falls
        through to the app-root static/ dir, which also doesn't have this file)."""
        r = client.get('/static/css/nonexistent-file.css', headers={'Host': 'testschool.localhost'})
        assert r.status_code == 404

    def test_admin_panel_static_unaffected_by_tenant_resolution(self, client):
        """Requests with no vessel host (g.tenant is None, e.g. the admin panel) must still
        fall back to the app-root static/ dir exactly as Flask's built-in route did."""
        r = client.get('/static/does-not-exist.css')
        assert r.status_code == 404

    def test_two_vessels_do_not_see_each_others_static_files(
        self, client, provisioned_vessel, seeded_platform
    ):
        """Cross-tenant isolation: a file written for one vessel must not leak into a
        request resolved against a different vessel's host."""
        tenant, _ = provisioned_vessel
        self._write_vessel_css(seeded_platform, tenant['vessel_slug'], contents=b'.by-a{color:blue}')

        from db_init import init_tenant_db
        from shared_backend.services.tenant_service import create_tenant
        instances_dir = str(seeded_platform / 'instances')
        os.makedirs(os.path.join(instances_dir, 'otherschool', 'templates'), exist_ok=True)
        init_tenant_db('otherschool', 'otherschool')
        create_tenant(
            slug='otherschool',
            name='Other School',
            subdomain='otherschool.localhost',
            business_type='school',
            schema_prefix='otherschool',
            instance_path=os.path.join(instances_dir, 'otherschool'),
        )
        # otherschool never gets a tokens.css written for it
        r = client.get('/static/css/tokens.css', headers={'Host': 'otherschool.localhost'})
        assert r.status_code == 404
