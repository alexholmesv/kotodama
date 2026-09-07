"""Tests for per-Familiar custom domain support (2026-08-26 addition — see the request
to make a Familiar reachable at a user's own registered domain, e.g. "www.masterkoldo.com",
in addition to its own <slug>.<BASE_DOMAIN> subdomain).

Covers the three moving parts:
1. is_custom_domain_available() — cross-table uniqueness (vessels + familiars), mirroring
   is_slug_available()'s existing guarantee for slugs (FAMILIARS.md §1.1).
2. create_familiar()/update_familiar_custom_domain() — the two ways to attach one, both
   going through the same uniqueness check.
3. get_familiar_by_host() / resolve_and_serve_familiar() — the actual end-to-end host
   resolution a visitor's browser exercises.
"""
import pytest

from shared_backend.services.familiar_service import create_familiar
from shared_backend.services.familiar_domain_service import (
    get_familiar_by_host,
    is_custom_domain_available,
)
from shared_backend.services.familiar_edit_service import update_familiar_custom_domain


# ---------------------------------------------------------------------------
# 1. is_custom_domain_available()
# ---------------------------------------------------------------------------

class TestCustomDomainAvailability:
    def test_available_when_unused(self, seeded_platform):
        assert is_custom_domain_available('www.masterkoldo.com') is True

    def test_unavailable_when_claimed_by_a_vessel(self, seeded_platform, provisioned_vessel):
        tenant, _ = provisioned_vessel
        from database import open_platform_db
        db = open_platform_db()
        db.execute(
            "UPDATE vessels SET custom_domain = ? WHERE vessel_slug = ?",
            ('www.masterkoldo.com', tenant['vessel_slug'])
        )
        db.commit()
        db.close()

        assert is_custom_domain_available('www.masterkoldo.com') is False

    def test_unavailable_when_claimed_by_another_familiar(self, seeded_platform, no_network_avatar):
        create_familiar(project_name='First', familiar_name='One', custom_domain='www.masterkoldo.com')
        assert is_custom_domain_available('www.masterkoldo.com') is False

    def test_available_for_a_familiar_excluding_its_own_current_slug(self, seeded_platform, no_network_avatar):
        familiar = create_familiar(project_name='First', familiar_name='One', custom_domain='www.masterkoldo.com')
        assert is_custom_domain_available('www.masterkoldo.com', exclude_familiar_slug=familiar['slug']) is True


# ---------------------------------------------------------------------------
# 2. Attaching a custom domain (at creation, and via post-creation edit)
# ---------------------------------------------------------------------------

class TestAttachingCustomDomain:
    def test_create_familiar_with_custom_domain(self, seeded_platform, no_network_avatar):
        familiar = create_familiar(project_name='Site', familiar_name='Koldo', custom_domain='www.masterkoldo.com')
        assert familiar['custom_domain'] == 'www.masterkoldo.com'

    def test_create_familiar_rejects_domain_already_in_use(self, seeded_platform, no_network_avatar):
        create_familiar(project_name='First', familiar_name='One', custom_domain='www.masterkoldo.com')
        with pytest.raises(ValueError, match='already in use'):
            create_familiar(project_name='Second', familiar_name='Two', custom_domain='www.masterkoldo.com')

    def test_update_familiar_custom_domain_attaches_it(self, seeded_platform, provisioned_familiar):
        updated = update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        assert updated['custom_domain'] == 'www.masterkoldo.com'

    def test_update_familiar_custom_domain_clears_it(self, seeded_platform, provisioned_familiar):
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        cleared = update_familiar_custom_domain(provisioned_familiar['slug'], '')
        assert cleared['custom_domain'] is None

    def test_update_familiar_custom_domain_rejects_domain_in_use_by_another_familiar(
        self, seeded_platform, no_network_avatar, provisioned_familiar
    ):
        create_familiar(project_name='Other', familiar_name='Other-One', custom_domain='www.masterkoldo.com')
        with pytest.raises(ValueError, match='already in use'):
            update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')

    def test_update_familiar_custom_domain_allows_reassigning_to_itself(self, seeded_platform, provisioned_familiar):
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        # Re-saving the same value it already owns must not trip the uniqueness check
        # against itself.
        updated = update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        assert updated['custom_domain'] == 'www.masterkoldo.com'


# ---------------------------------------------------------------------------
# 3. Host resolution — the actual visitor-facing behavior
# ---------------------------------------------------------------------------

class TestGetFamiliarByHost:
    def test_resolves_by_slug_subdomain_unchanged(self, seeded_platform, provisioned_familiar):
        found = get_familiar_by_host(provisioned_familiar['subdomain'])
        assert found is not None
        assert found['slug'] == provisioned_familiar['slug']

    def test_resolves_by_custom_domain(self, seeded_platform, provisioned_familiar):
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        found = get_familiar_by_host('www.masterkoldo.com')
        assert found is not None
        assert found['slug'] == provisioned_familiar['slug']

    def test_does_not_match_bare_apex_when_only_www_is_set(self, seeded_platform, provisioned_familiar):
        """Exact-match only, same as Vessels — no www/apex normalization (LOCKED per the
        2026-08-26 decision: consistency with resolve_tenant()'s existing behavior over
        cleverness)."""
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        assert get_familiar_by_host('masterkoldo.com') is None

    def test_unrelated_host_matches_nothing(self, seeded_platform, provisioned_familiar):
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        assert get_familiar_by_host('totally-unrelated.example.com') is None


class TestEndToEndServing:
    def test_visiting_the_custom_domain_serves_the_familiar(self, client, seeded_platform, provisioned_familiar):
        update_familiar_custom_domain(provisioned_familiar['slug'], 'www.masterkoldo.com')
        r = client.get('/', headers={'Host': 'www.masterkoldo.com'})
        assert r.status_code == 200

    def test_visiting_an_unattached_domain_still_404s(self, client, seeded_platform, provisioned_familiar):
        """Not '/' — app.py's global index() route redirects (302) to admin login for
        ANY unmatched host, tenant-or-not, since resolve_and_serve_familiar() returning
        None just lets normal Flask routing continue and index() doesn't care about host.
        A path no blueprint owns is what actually proves this host resolved to nothing."""
        r = client.get('/nonexistent-file.html', headers={'Host': 'www.masterkoldo.com'})
        assert r.status_code == 404
