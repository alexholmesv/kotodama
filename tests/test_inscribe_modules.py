"""The Scrying Pool's Inscribe dialog lists the modules a vessel's archetype offers and enables them properly."""
import pytest


def _cfg(tenant):
    from shared_backend.services.superuser_service import get_tenant_by_slug
    from shared_backend.services.tenant_service import get_tenant_config
    return get_tenant_config(get_tenant_by_slug(tenant['vessel_slug']))


def _inscribe_url(tenant):
    return f"/test_admin/vessels/{tenant['vessel_slug']}/inscribe"


@pytest.fixture()
def migrations_log(monkeypatch):
    """Record run_migrations calls instead of touching the vessel database."""
    import vessel_engine.modules.class_tracker as mod
    calls = []
    monkeypatch.setattr(mod, 'run_migrations', lambda tenant: calls.append(tenant['vessel_slug']))
    return calls


def test_dialog_offers_only_modules_for_the_vessels_archetype(authed_admin_client, provisioned_vessel):
    slug = provisioned_vessel[0]['vessel_slug']   # a school vessel
    html = authed_admin_client.get('/test_admin/the_scrying_pool').get_data(as_text=True)
    dialog = html[html.index(f'id="inscribe-modal-{slug}"'):]
    dialog = dialog[:dialog.index('Save Runes')]
    assert 'name="feature_class_tracker"' in dialog          # offered to schools, not yet set up
    assert 'name="feature_promotions"' not in dialog         # performing_arts_school only
    assert 'name="feature_self_checkin"' not in dialog


def test_switching_a_module_on_runs_its_migrations_and_saves_the_flag(authed_admin_client, provisioned_vessel, migrations_log):
    tenant = provisioned_vessel[0]
    authed_admin_client.post(_inscribe_url(tenant), data={'feature_class_tracker': '1'})
    assert migrations_log == [tenant['vessel_slug']]
    assert _cfg(tenant)['features']['class_tracker'] is True


def test_a_module_already_on_is_not_migrated_again(authed_admin_client, provisioned_vessel, migrations_log):
    tenant = provisioned_vessel[0]
    authed_admin_client.post(_inscribe_url(tenant), data={'feature_class_tracker': '1'})
    authed_admin_client.post(_inscribe_url(tenant), data={'feature_class_tracker': '1'})
    assert migrations_log == [tenant['vessel_slug']]          # second save: already enabled


def test_a_module_the_archetype_is_not_offered_is_ignored(authed_admin_client, provisioned_vessel):
    tenant = provisioned_vessel[0]
    authed_admin_client.post(_inscribe_url(tenant), data={'feature_promotions': '1', 'feature_made_up': '1'})
    features = _cfg(tenant).get('features', {})
    assert 'promotions' not in features and 'made_up' not in features


def test_failed_migration_leaves_the_module_off(authed_admin_client, provisioned_vessel, monkeypatch):
    import vessel_engine.modules.class_tracker as mod
    tenant = provisioned_vessel[0]

    def boom(_tenant):
        raise RuntimeError('disk full')
    monkeypatch.setattr(mod, 'run_migrations', boom)
    r = authed_admin_client.post(_inscribe_url(tenant), data={'feature_class_tracker': '1'}, follow_redirects=True)
    assert not _cfg(tenant).get('features', {}).get('class_tracker')
    assert 'could not be enabled' in r.get_data(as_text=True)


def test_switching_a_module_off_keeps_the_flag_false(authed_admin_client, provisioned_vessel, migrations_log):
    tenant = provisioned_vessel[0]
    authed_admin_client.post(_inscribe_url(tenant), data={'feature_class_tracker': '1'})
    authed_admin_client.post(_inscribe_url(tenant), data={})
    assert _cfg(tenant)['features']['class_tracker'] is False
