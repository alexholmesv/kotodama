"""
Automated equivalents of MASTER_PLAN.md's 6.5.10 manual pentest checklist for
Familiar hosting isolation (FAMILIARS.md §1). A Familiar must never be usable to
attack Kotodama or a Vessel — this suite is the regression guard for that promise.

Two of the six checks (cross-origin fetch, iframe isolation) are ultimately enforced
by the *browser* reading headers Kotodama sets (CSP connect-src/frame-ancestors,
X-Frame-Options) — a server-side test can't literally drive two browser tabs against
each other. What's tested here is the exact header contract a browser relies on to
block those things; that's the correct and complete scope for an automated suite.
A live two-browser pass (MASTER_PLAN.md 6.5.10's original manual script) remains the
way to confirm actual browser behavior once, but does not need re-running for every
future change the way this suite does.
"""
import io
import os
import shutil

import pytest
from werkzeug.datastructures import FileStorage

from vessel_engine.familiars_bp import CONTENT_SECURITY_POLICY


def _familiar_headers(familiar):
    return {'Host': familiar['subdomain']}


def _fake_upload(content: bytes = b'<p>test</p>'):
    """A minimal FileStorage for save_uploaded_file() — its own .filename is unused;
    save_uploaded_file() takes the filename to validate as a separate argument."""
    return FileStorage(stream=io.BytesIO(content), filename='ignored')


def _write_familiar_file(familiar, relative_path: str, content: str = 'private') -> str:
    """Write a file inside the Familiar's folder and return its full path."""
    full_path = os.path.join(familiar['folder_path'], relative_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, 'w') as handle:
        handle.write(content)
    return full_path


# ---------------------------------------------------------------------------
# 1. Cookie isolation
# ---------------------------------------------------------------------------

class TestCookieIsolation:
    def test_session_cookie_has_no_domain_scope(self, flask_app):
        """The single guarantee everything else here assumes: Flask's
        SESSION_COOKIE_DOMAIN must stay unset, giving a host-only cookie. If this is
        ever set to a shared base domain, every subdomain -- including every
        Familiar -- would receive Kotodama's session cookie (FAMILIARS.md §1.2).
        This is a regression test for exactly the fragility that section calls out."""
        assert flask_app.config.get('SESSION_COOKIE_DOMAIN') is None

    def test_visiting_familiar_does_not_set_a_session_cookie(self, client, provisioned_familiar):
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        assert r.status_code == 200
        set_cookie = r.headers.get('Set-Cookie', '')
        assert 'session=' not in set_cookie


# ---------------------------------------------------------------------------
# 2. Cross-origin fetch blocked
# ---------------------------------------------------------------------------

class TestCrossOriginFetchBlocked:
    def test_familiar_response_has_self_only_connect_src(self, client, provisioned_familiar):
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        csp = r.headers.get('Content-Security-Policy', '')
        assert "connect-src 'self'" in csp

    def test_familiar_response_grants_no_cors_access(self, client, provisioned_familiar):
        """No Access-Control-Allow-Origin means a fetch() from the Familiar's own
        origin to Kotodama (or vice versa) has no CORS grant to succeed under --
        combined with connect-src 'self' above, this is what makes a browser's
        fetch() call throw rather than reach the other origin."""
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        assert 'Access-Control-Allow-Origin' not in r.headers

    def test_familiar_csp_matches_the_locked_policy_exactly(self, client, provisioned_familiar):
        """Regression guard against an accidental CSP downgrade (e.g. someone adding
        'unsafe-eval' or loosening connect-src for an unrelated reason)."""
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        assert r.headers.get('Content-Security-Policy') == CONTENT_SECURITY_POLICY


# ---------------------------------------------------------------------------
# 3. Upload path-traversal + extension rejection
# ---------------------------------------------------------------------------

class TestUploadHygiene:
    def test_disallowed_extension_is_rejected(self, provisioned_familiar):
        from shared_backend.services.familiar_edit_service import save_uploaded_file

        with pytest.raises(ValueError, match='not allowed'):
            save_uploaded_file(provisioned_familiar['slug'], 'evil.php', _fake_upload())

    def test_path_traversal_with_disallowed_extension_is_rejected(self, provisioned_familiar):
        from shared_backend.services.familiar_edit_service import save_uploaded_file

        with pytest.raises(ValueError):
            save_uploaded_file(
                provisioned_familiar['slug'], '../../../evil.php', _fake_upload()
            )

    def test_path_traversal_with_allowed_extension_lands_safely_inside_folder(
        self, provisioned_familiar
    ):
        """secure_filename() strips path components rather than rejecting the whole
        upload -- the documented, correct behavior (MASTER_PLAN.md 6.5.10 check 3):
        '../../../evil.txt' becomes 'evil.txt' with nowhere to escape to, landing
        inside the Familiar's own folder rather than outside it."""
        from shared_backend.services.familiar_edit_service import save_uploaded_file

        saved_path = save_uploaded_file(
            provisioned_familiar['slug'], '../../../evil.txt', _fake_upload()
        )
        folder_real = os.path.realpath(provisioned_familiar['folder_path'])
        assert os.path.dirname(os.path.realpath(saved_path)) == folder_real

    def test_unknown_slug_is_rejected(self, seeded_platform):
        # seeded_platform gives an isolated, initialised platform DB (the machine's own DB is not guaranteed).
        from shared_backend.services.familiar_edit_service import save_uploaded_file

        with pytest.raises(ValueError, match='No Familiar found'):
            save_uploaded_file('does-not-exist', 'fine.html', _fake_upload())

    def test_allowed_extension_actually_saves(self, provisioned_familiar):
        from shared_backend.services.familiar_edit_service import save_uploaded_file

        saved_path = save_uploaded_file(
            provisioned_familiar['slug'], 'style.css', _fake_upload(b'body{}')
        )
        assert os.path.isfile(saved_path)


# ---------------------------------------------------------------------------
# 4. Iframe isolation, both directions
# ---------------------------------------------------------------------------

class TestIframeIsolation:
    def test_familiar_response_blocks_being_framed(self, client, provisioned_familiar):
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        assert r.headers.get('X-Frame-Options') == 'SAMEORIGIN'
        assert "frame-ancestors 'self'" in r.headers.get('Content-Security-Policy', '')

    def test_kotodama_admin_login_also_blocks_being_framed(self, client):
        """The other direction: a Familiar's own JS trying to iframe Kotodama's admin
        must be refused too. This header is app-wide (apply_security_headers in
        app.py), so any Kotodama page proves it -- the admin login page is the one a
        Familiar would have the best reason to target."""
        r = client.get('/test_admin/login')
        assert r.headers.get('X-Frame-Options') == 'SAMEORIGIN'


# ---------------------------------------------------------------------------
# 5. Missing-folder resilience
# ---------------------------------------------------------------------------

class TestMissingFolderResilience:
    def test_deleted_folder_serves_plain_404_not_500(self, client, provisioned_familiar):
        shutil.rmtree(provisioned_familiar['folder_path'])
        r = client.get('/', headers=_familiar_headers(provisioned_familiar))
        assert r.status_code == 404

    def test_health_check_flips_status_without_raising(self, provisioned_familiar):
        from shared_backend.services.familiar_service import (
            refresh_familiar_health, get_familiar_by_slug,
        )

        shutil.rmtree(provisioned_familiar['folder_path'])
        refresh_familiar_health()  # must not raise
        row = get_familiar_by_slug(provisioned_familiar['slug'])
        assert row['health_status'] == 'missing_folder'

    def test_dashboard_survives_a_missing_folder(self, authed_admin_client, provisioned_familiar):
        shutil.rmtree(provisioned_familiar['folder_path'])
        r = authed_admin_client.get('/test_admin/familiars')
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# 6. Slug collision rejection
# ---------------------------------------------------------------------------

class TestSlugCollisionRejection:
    def test_familiar_cannot_claim_an_existing_vessel_slug(self, provisioned_vessel, no_network_avatar):
        """provisioned_vessel's slug is 'testschool'. familiar_name='Testschool' +
        project_name='-' slugifies to the same 'testschool' (see
        familiar_service._slugify) -- must be rejected, not silently create an
        ambiguous host that could resolve to either tenant."""
        from shared_backend.services.familiar_service import create_familiar

        with pytest.raises(ValueError, match='already in use'):
            create_familiar(project_name='-', familiar_name='Testschool')

    def test_second_familiar_cannot_claim_the_same_slug(self, provisioned_familiar, no_network_avatar):
        from shared_backend.services.familiar_service import create_familiar

        with pytest.raises(ValueError, match='already in use'):
            create_familiar(project_name='Familiar', familiar_name='Security-Test')


# ---------------------------------------------------------------------------
# Hidden files are never served (FAMILIARS.md §1.8)
# ---------------------------------------------------------------------------

class TestHiddenFilesAreNotServed:
    @pytest.mark.parametrize('url_path, file_path', [
        ('/.git/HEAD', '.git/HEAD'),
        ('/.git/config', '.git/config'),
        ('/%2egit/config', '.git/config'),
        ('/client/%2e%2e/.git/config', '.git/config'),
        ('/.env', '.env'),
        ('/client/.env', 'client/.env'),
        ('/.github/workflows/ci.yml', '.github/workflows/ci.yml'),
    ])
    def test_hidden_path_returns_404(self, client, provisioned_familiar, url_path, file_path):
        full_path = os.path.join(provisioned_familiar['folder_path'], file_path)
        if not os.path.isfile(full_path):
            _write_familiar_file(provisioned_familiar, file_path)

        r = client.get(url_path, headers=_familiar_headers(provisioned_familiar))

        assert r.status_code == 404

    def test_symlink_to_a_hidden_file_returns_404(self, client, provisioned_familiar):
        target = _write_familiar_file(provisioned_familiar, '.env')
        os.symlink(target, os.path.join(provisioned_familiar['folder_path'], 'notes.txt'))

        r = client.get('/notes.txt', headers=_familiar_headers(provisioned_familiar))

        assert r.status_code == 404

    def test_symlink_leaving_the_folder_returns_404(self, client, provisioned_familiar, tmp_path):
        outside = tmp_path / 'outside.txt'
        outside.write_text('private')
        os.symlink(outside, os.path.join(provisioned_familiar['folder_path'], 'notes.txt'))

        r = client.get('/notes.txt', headers=_familiar_headers(provisioned_familiar))

        assert r.status_code == 404

    def test_null_byte_returns_404_not_500(self, client, provisioned_familiar):
        r = client.get('/index.html%00', headers=_familiar_headers(provisioned_familiar))

        assert r.status_code == 404

    def test_nested_public_file_is_still_served(self, client, provisioned_familiar):
        _write_familiar_file(provisioned_familiar, 'client/index.html', '<p>public</p>')

        r = client.get('/client/index.html', headers=_familiar_headers(provisioned_familiar))

        assert r.status_code == 200
        assert b'public' in r.data
