"""
Step 12 — Validation Harness: vessel route security, tenant isolation gatekeepers,
bcrypt hardening, and KamiSama shadow exclusion from vessel sessions.
"""
import os
import uuid
import sqlite3
import pytest

from dotenv import load_dotenv
load_dotenv()


def _fernet_key() -> str:
    from cryptography.fernet import Fernet
    return Fernet.generate_key().decode()


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

class TestSecurityHeaders:
    def test_x_content_type_options_present(self, client):
        r = client.get('/')
        assert r.headers.get('X-Content-Type-Options') == 'nosniff'

    def test_x_frame_options_present(self, client):
        r = client.get('/')
        assert r.headers.get('X-Frame-Options') == 'SAMEORIGIN'

    def test_referrer_policy_present(self, client):
        r = client.get('/')
        assert 'Referrer-Policy' in r.headers

    def test_admin_login_has_security_headers(self, client):
        r = client.get('/test_admin/login')
        assert r.headers.get('X-Content-Type-Options') == 'nosniff'
        assert r.headers.get('X-Frame-Options') == 'SAMEORIGIN'


# ---------------------------------------------------------------------------
# Vessel route auth gate — unauthenticated access must redirect to login
# ---------------------------------------------------------------------------

class TestVesselAuthGate:
    def _vessel_host_headers(self):
        return {'Host': 'testschool.localhost'}

    def test_dashboard_without_auth_redirects(self, client, provisioned_vessel):
        r = client.get('/dashboard', headers=self._vessel_host_headers())
        assert r.status_code in (302, 301)
        assert '/login' in r.headers['Location']

    def test_students_without_auth_redirects(self, client, provisioned_vessel):
        r = client.get('/students', headers=self._vessel_host_headers())
        assert r.status_code in (302, 301)

    def test_financials_without_auth_redirects(self, client, provisioned_vessel):
        r = client.get('/financials', headers=self._vessel_host_headers())
        assert r.status_code in (302, 301)

    def test_classes_without_auth_redirects(self, client, provisioned_vessel):
        r = client.get('/classes', headers=self._vessel_host_headers())
        assert r.status_code in (302, 301)

    def test_vessel_routes_404_on_unknown_host(self, client):
        r = client.get('/dashboard', headers={'Host': 'notregistered.localhost'})
        assert r.status_code == 404

    def test_login_page_accessible_on_vessel_host(self, client, provisioned_vessel):
        r = client.get('/login', headers=self._vessel_host_headers())
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Vessel login — credential validation
# ---------------------------------------------------------------------------

class TestVesselLogin:
    def _headers(self):
        return {'Host': 'testschool.localhost'}

    def test_valid_owner_login_succeeds(self, client, vessel_owner, provisioned_vessel):
        person, identity, temp_pw = vessel_owner
        r = client.post(
            '/login',
            data={'email': 'owner@testschool.local', 'password': temp_pw},
            headers=self._headers(),
            follow_redirects=False,
        )
        assert r.status_code == 302
        assert '/dashboard' in r.headers['Location']

    def test_wrong_password_fails(self, client, vessel_owner, provisioned_vessel):
        r = client.post(
            '/login',
            data={'email': 'owner@testschool.local', 'password': 'wrongpass'},
            headers=self._headers(),
            follow_redirects=False,
        )
        assert r.status_code == 200
        assert b'Invalid' in r.data or b'credentials' in r.data.lower()

    def test_unknown_email_fails(self, client, provisioned_vessel):
        r = client.post(
            '/login',
            data={'email': 'nobody@test.local', 'password': 'whatever'},
            headers=self._headers(),
            follow_redirects=False,
        )
        assert r.status_code == 200

    def test_kamisama_blocked_from_vessel_login(self, client, provisioned_vessel):
        """KamiSama must never obtain a vessel session."""
        r = client.post(
            '/login',
            data={'email': 'kami@test.local', 'password': 'TestKamiPass123!'},
            headers=self._headers(),
            follow_redirects=False,
        )
        # Should not redirect to dashboard — either stays on login page or gets 403
        location = r.headers.get('Location', '')
        assert '/dashboard' not in location

    def test_user_from_different_vessel_cannot_login_here(self, client, provisioned_vessel, seeded_platform):
        """A person with no identity in this vessel must be rejected."""
        import bcrypt
        db_path = str(seeded_platform / 'kotodama.db')
        conn = sqlite3.connect(db_path)
        person_id = str(uuid.uuid4())
        pw_hash = bcrypt.hashpw(b'OtherPass1!', bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO persons (id, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, ?)",
            (person_id, 'alien@other.local', pw_hash, 'Alien User', 'tenant_admin')
        )
        conn.commit()
        conn.close()

        r = client.post(
            '/login',
            data={'email': 'alien@other.local', 'password': 'OtherPass1!'},
            headers={'Host': 'testschool.localhost'},
            follow_redirects=False,
        )
        location = r.headers.get('Location', '')
        assert '/dashboard' not in location


# ---------------------------------------------------------------------------
# Finance access lockout
# ---------------------------------------------------------------------------

class TestFinancialLockout:
    def _login_as_owner(self, client, vessel_owner):
        person, identity, temp_pw = vessel_owner
        client.post(
            '/login',
            data={'email': 'owner@testschool.local', 'password': temp_pw},
            headers={'Host': 'testschool.localhost'},
        )

    def _create_non_owner(self, seeded_platform, tenant_slug):
        import bcrypt
        db_path = str(seeded_platform / 'kotodama.db')
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        person_id = str(uuid.uuid4())
        pw_hash = bcrypt.hashpw(b'TeacherPass1!', bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO persons (id, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, ?)",
            (person_id, 'teacher@testschool.local', pw_hash, 'Test Teacher', 'tenant_user')
        )
        identity_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO identities (id, person_id, tenant_slug, identity_type, can_view_finances, is_owner)
               VALUES (?, ?, ?, 'teacher', 0, 0)""",
            (identity_id, person_id, tenant_slug)
        )
        conn.commit()
        conn.close()
        return 'teacher@testschool.local', 'TeacherPass1!'

    def test_owner_can_access_financials(self, client, vessel_owner, provisioned_vessel):
        self._login_as_owner(client, vessel_owner)
        r = client.get('/financials', headers={'Host': 'testschool.localhost'})
        assert r.status_code == 200

    def test_non_owner_cannot_access_financials(self, client, provisioned_vessel, seeded_platform):
        tenant, _ = provisioned_vessel
        email, pw = self._create_non_owner(seeded_platform, tenant['vessel_slug'])
        client.post(
            '/login',
            data={'email': email, 'password': pw},
            headers={'Host': 'testschool.localhost'},
        )
        r = client.get('/financials', headers={'Host': 'testschool.localhost'})
        assert r.status_code == 403

    def test_unauthenticated_cannot_post_financial_entry(self, client, provisioned_vessel):
        r = client.post(
            '/financials/new',
            data={'entry_type': 'revenue', 'category': 'subscription', 'amount': '100'},
            headers={'Host': 'testschool.localhost'},
        )
        assert r.status_code in (302, 403)


# ---------------------------------------------------------------------------
# Cross-tenant isolation at route level
# ---------------------------------------------------------------------------

class TestCrossTenantRouteIsolation:
    def test_vessel_b_session_invalid_on_vessel_a_routes(
        self, client, provisioned_vessel, seeded_platform
    ):
        """
        A session authenticated against vessel B must not give access to vessel A routes.
        """
        import bcrypt
        from db_init import init_tenant_db
        from shared_backend.services.tenant_service import create_tenant

        # Create a second vessel
        slug_b = 'othervessel'
        prefix_b = 'othervessel'
        instances_dir = str(seeded_platform / 'instances')
        os.makedirs(os.path.join(instances_dir, slug_b, 'templates'), exist_ok=True)
        init_tenant_db(slug_b, prefix_b)
        create_tenant(
            slug=slug_b, name='Other Vessel', subdomain='other.localhost',
            business_type='school', schema_prefix=prefix_b,
            instance_path=os.path.join(instances_dir, slug_b),
        )

        # Create a person with identity ONLY in vessel B
        db_path = str(seeded_platform / 'kotodama.db')
        conn = sqlite3.connect(db_path)
        person_id = str(uuid.uuid4())
        pw_hash = bcrypt.hashpw(b'VesselBPass1!', bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO persons (id, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, ?)",
            (person_id, 'user@other.local', pw_hash, 'B User', 'tenant_admin')
        )
        conn.execute(
            "INSERT INTO identities (id, person_id, tenant_slug, identity_type, is_owner, can_view_finances) VALUES (?, ?, ?, 'owner', 1, 1)",
            (str(uuid.uuid4()), person_id, slug_b)
        )
        conn.commit()
        conn.close()

        # Login to vessel B
        client.post(
            '/login',
            data={'email': 'user@other.local', 'password': 'VesselBPass1!'},
            headers={'Host': 'other.localhost'},
        )

        # Attempt to access vessel A routes with the vessel B session
        r = client.get('/dashboard', headers={'Host': 'testschool.localhost'})
        # Must redirect to login (vessel_slug in session doesn't match testschool)
        assert r.status_code in (302, 301, 403)
        location = r.headers.get('Location', '')
        assert '/dashboard' not in location or r.status_code != 200


# ---------------------------------------------------------------------------
# Provision script validation
# ---------------------------------------------------------------------------

class TestProvisionScript:
    def test_invalid_slug_raises(self, seeded_platform):
        from scripts.provision_new_instance import validate_inputs
        instances_dir = str(seeded_platform / 'instances')
        forge_dir = os.path.join(os.path.dirname(__file__), '..', 'templates_forge')
        with pytest.raises(ValueError, match='Invalid slug'):
            validate_inputs('UPPERCASE', 'x.local', 'school', instances_dir, forge_dir)

    def test_invalid_archetype_raises(self, seeded_platform):
        from scripts.provision_new_instance import validate_inputs
        instances_dir = str(seeded_platform / 'instances')
        forge_dir = os.path.join(os.path.dirname(__file__), '..', 'templates_forge')
        with pytest.raises(ValueError, match='archetype'):
            validate_inputs('valid-slug', 'x.local', 'nonexistent', instances_dir, forge_dir)

    def test_slug_prefix_conversion(self):
        from scripts.provision_new_instance import _slug_to_prefix
        assert _slug_to_prefix('big-yes') == 'big_yes'
        assert _slug_to_prefix('dojodesk') == 'dojodesk'
        assert _slug_to_prefix('my-cool-studio') == 'my_cool_studio'

    def test_full_provision_creates_db_and_tenant(self, seeded_platform):
        from scripts.provision_new_instance import provision
        result = provision(
            slug='testprovision',
            name='Test Provision School',
            subdomain='testprovision.localhost',
            archetype='school',
            enable_git=False,
        )
        assert result['slug'] == 'testprovision'

        # Verify vessel record in DB
        from database import open_platform_db
        db = open_platform_db()
        row = db.execute("SELECT * FROM vessels WHERE vessel_slug = 'testprovision'").fetchone()
        db.close()
        assert row is not None
        assert row['elemental_affinity'] == 'school'

        # Verify vessel DB exists with correct tables
        db_path = os.path.join(str(seeded_platform / 'instances'), 'testprovision', 'testprovision.db')
        assert os.path.exists(db_path)
        conn = sqlite3.connect(db_path)
        tables = [t[0] for t in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        conn.close()
        assert 'testprovision_clients' in tables
        assert 'testprovision_wealth_tapestry' in tables
        assert 'testprovision_classes' in tables

    def test_duplicate_slug_raises(self, seeded_platform):
        from scripts.provision_new_instance import provision, validate_inputs
        provision(
            slug='dupslug',
            name='Dup Slug A',
            subdomain='dupslug-a.localhost',
            archetype='school',
            enable_git=False,
        )
        instances_dir = str(seeded_platform / 'instances')
        forge_dir = os.path.join(os.path.dirname(__file__), '..', 'templates_forge')
        with pytest.raises((ValueError, FileExistsError)):
            validate_inputs('dupslug', 'dupslug-b.localhost', 'school', instances_dir, forge_dir)


# ---------------------------------------------------------------------------
# Capture Echo validation
# ---------------------------------------------------------------------------

class TestCaptureEcho:
    def test_capture_echo_creates_archetype(self, seeded_platform):
        from scripts.provision_new_instance import provision
        from scripts.extract_to_template import capture_echo

        provision(
            slug='echosource',
            name='Echo Source',
            subdomain='echosource.localhost',
            archetype='school',
            enable_git=False,
        )
        forge_dir = os.path.join(os.path.dirname(__file__), '..', 'templates_forge')
        output_name = 'echo_captured_test'
        output_path = os.path.join(forge_dir, output_name)

        try:
            result = capture_echo(slug='echosource', output_name=output_name)
            assert os.path.isdir(result)
            assert os.path.exists(os.path.join(result, 'config.json'))
            with open(os.path.join(result, 'config.json')) as f:
                import json
                cfg = json.load(f)
            assert cfg['archetype'] == output_name
            assert cfg['captured_from'] == 'echosource'
        finally:
            import shutil
            if os.path.isdir(output_path):
                shutil.rmtree(output_path)

    def test_duplicate_output_name_raises(self, seeded_platform):
        from scripts.extract_to_template import capture_echo
        from scripts.provision_new_instance import provision

        provision(
            slug='echodup',
            name='Echo Dup',
            subdomain='echodup.localhost',
            archetype='school',
            enable_git=False,
        )
        forge_dir = os.path.join(os.path.dirname(__file__), '..', 'templates_forge')
        output_name = 'echo_dup_test'
        output_path = os.path.join(forge_dir, output_name)
        try:
            capture_echo(slug='echodup', output_name=output_name)
            with pytest.raises(FileExistsError):
                capture_echo(slug='echodup', output_name=output_name)
        finally:
            import shutil
            if os.path.isdir(output_path):
                shutil.rmtree(output_path)
