"""
Ticket tiers persistence (Phase 6.12b).
- DB layer: tiers survive a fresh read, update/delete work, unknown tier_type
  falls back to 'other', and deleting a show (or all shows) removes its tiers.
"""
import pytest

from vessel_engine.modules.shows.db import (
    add_ticket_tier,
    create_show,
    delete_all_shows,
    delete_show,
    delete_ticket_tier,
    get_ticket_tier,
    get_ticket_tiers,
    update_ticket_tier,
)


@pytest.fixture()
def vessel_ctx(flask_app, provisioned_vessel):
    """Yield the provisioned vessel's tenant dict inside an app context."""
    tenant, _ = provisioned_vessel
    with flask_app.app_context():
        yield tenant


@pytest.fixture()
def show_id(vessel_ctx):
    return create_show(vessel_ctx, title='Friday Improv', date='2026-10-02')


class TestTicketTierDb:
    def test_new_show_has_no_tiers(self, vessel_ctx, show_id):
        assert get_ticket_tiers(vessel_ctx, show_id) == []

    def test_added_tier_is_persisted(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, 'Early Bird', 'discount', 40, 12.5)
        stored = get_ticket_tiers(vessel_ctx, show_id)
        assert [t['id'] for t in stored] == [tier['id']]
        assert stored[0]['label'] == 'Early Bird'
        assert stored[0]['tier_type'] == 'discount'
        assert stored[0]['quantity'] == 40
        assert stored[0]['unit_price'] == 12.5

    def test_tiers_are_scoped_to_their_show(self, vessel_ctx, show_id):
        other_show = create_show(vessel_ctx, title='Saturday Improv')
        add_ticket_tier(vessel_ctx, other_show, 'Door', 'door', 10, 15)
        assert get_ticket_tiers(vessel_ctx, show_id) == []

    def test_unknown_tier_type_falls_back_to_other(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, 'VIP', 'platinum', 5, 30)
        assert tier['tier_type'] == 'other'

    def test_blank_label_falls_back_to_standard(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, '   ', 'full_price', 5, 10)
        assert tier['label'] == 'Standard'

    def test_update_changes_only_allowed_fields(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, 'Standard', 'full_price', 50, 10)
        assert update_ticket_tier(vessel_ctx, tier['id'], quantity=60, show_id='sh_hijack')
        updated = get_ticket_tier(vessel_ctx, tier['id'])
        assert updated['quantity'] == 60
        assert updated['show_id'] == show_id

    def test_update_missing_tier_returns_false(self, vessel_ctx):
        assert update_ticket_tier(vessel_ctx, 'tt_missing', quantity=1) is False

    def test_delete_tier(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, 'Standard', 'full_price', 50, 10)
        assert delete_ticket_tier(vessel_ctx, tier['id']) is True
        assert get_ticket_tiers(vessel_ctx, show_id) == []
        assert delete_ticket_tier(vessel_ctx, tier['id']) is False

    def test_delete_show_removes_its_tiers(self, vessel_ctx, show_id):
        tier = add_ticket_tier(vessel_ctx, show_id, 'Standard', 'full_price', 50, 10)
        delete_show(vessel_ctx, show_id)
        assert get_ticket_tier(vessel_ctx, tier['id']) is None

    def test_delete_all_shows_removes_all_tiers(self, vessel_ctx, show_id):
        other_show = create_show(vessel_ctx, title='Saturday Improv')
        t1 = add_ticket_tier(vessel_ctx, show_id, 'A', 'door', 1, 1)
        t2 = add_ticket_tier(vessel_ctx, other_show, 'B', 'door', 1, 1)
        delete_all_shows(vessel_ctx)
        assert get_ticket_tier(vessel_ctx, t1['id']) is None
        assert get_ticket_tier(vessel_ctx, t2['id']) is None


# ── API layer ─────────────────────────────────────────────────────────────────

HOST = {'Host': 'testschool.localhost'}


@pytest.fixture()
def owner_client(client, vessel_owner):
    """Test client logged in as the test vessel's owner."""
    _, _, temp_pw = vessel_owner
    client.post(
        '/login',
        data={'email': 'owner@testschool.local', 'password': temp_pw},
        headers=HOST,
    )
    return client


@pytest.fixture()
def api_show_id(flask_app, provisioned_vessel):
    """Create a show for the HTTP-layer tests below.

    These routes are gated with @require_feature('shows') as of Phase 14.2
    (vessel_engine/modules/shows/) — a freshly provisioned vessel has no
    Rune flags for optional modules by default (shows is not in
    tenant_service.DEFAULT_CONFIG, and nothing yet wires create_tenant()'s
    config_overrides for it; that is Phase 14.3's job). Explicitly enabling
    it here mirrors what BigYes's real production Runes must also have set
    (see MASTER_PLAN Phase 14.2) for its shows pages to keep working.
    """
    tenant, slug = provisioned_vessel
    with flask_app.app_context():
        from shared_backend.services.tenant_service import get_tenant_config, update_tenant_config
        existing_features = get_tenant_config(tenant).get('features', {})
        update_tenant_config(slug, {'features': {**existing_features, 'shows': True}})
        return create_show(tenant, title='API Improv')


def _add(client, show_id, **overrides):
    payload = {'label': 'Early Bird', 'tier_type': 'discount', 'quantity': 40, 'unit_price': 12.5}
    payload.update(overrides)
    return client.post(f'/api/show/{show_id}/ticket-tiers/add', json=payload, headers=HOST)


class TestTicketTierApi:
    def test_added_tier_survives_a_fresh_get(self, owner_client, api_show_id):
        """The 6.12b bug: tiers vanished on reopen because GET always returned []."""
        added = _add(owner_client, api_show_id)
        assert added.status_code == 201
        tier = added.get_json()['tier']
        listed = owner_client.get(f'/api/show/{api_show_id}/ticket-tiers', headers=HOST)
        assert listed.status_code == 200
        assert [t['id'] for t in listed.get_json()['tiers']] == [tier['id']]

    def test_add_rejects_missing_label(self, owner_client, api_show_id):
        assert _add(owner_client, api_show_id, label='  ').status_code == 400

    def test_add_rejects_zero_quantity(self, owner_client, api_show_id):
        assert _add(owner_client, api_show_id, quantity=0).status_code == 400

    def test_add_rejects_negative_price(self, owner_client, api_show_id):
        assert _add(owner_client, api_show_id, unit_price=-1).status_code == 400

    def test_add_to_unknown_show_is_404(self, owner_client):
        assert _add(owner_client, 'sh_missing').status_code == 404

    def test_get_unknown_show_is_404(self, owner_client):
        res = owner_client.get('/api/show/sh_missing/ticket-tiers', headers=HOST)
        assert res.status_code == 404

    def test_update_persists(self, owner_client, api_show_id):
        tier = _add(owner_client, api_show_id).get_json()['tier']
        res = owner_client.post(f'/api/show/ticket-tier/{tier["id"]}/update',
                                json={'quantity': 55}, headers=HOST)
        assert res.status_code == 200
        assert res.get_json()['tier']['quantity'] == 55

    def test_update_with_nothing_to_change_is_400(self, owner_client, api_show_id):
        tier = _add(owner_client, api_show_id).get_json()['tier']
        res = owner_client.post(f'/api/show/ticket-tier/{tier["id"]}/update',
                                json={}, headers=HOST)
        assert res.status_code == 400

    def test_delete_persists(self, owner_client, api_show_id):
        tier = _add(owner_client, api_show_id).get_json()['tier']
        res = owner_client.post(f'/api/show/ticket-tier/{tier["id"]}/delete', headers=HOST)
        assert res.status_code == 200
        listed = owner_client.get(f'/api/show/{api_show_id}/ticket-tiers', headers=HOST)
        assert listed.get_json()['tiers'] == []

    def test_delete_unknown_tier_is_404(self, owner_client):
        res = owner_client.post('/api/show/ticket-tier/tt_missing/delete', headers=HOST)
        assert res.status_code == 404

    def test_requires_login(self, client, api_show_id):
        res = client.get(f'/api/show/{api_show_id}/ticket-tiers', headers=HOST)
        assert res.status_code in (302, 401, 403)
