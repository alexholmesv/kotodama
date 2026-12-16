"""Grade lists from Runes (vessel_engine/belt_ranks.py) and scripts/apply_vessel_runes.py."""
import json
import os

import pytest

from shared_backend.services.tenant_service import get_tenant_config, update_tenant_config
from vessel_engine.belt_ranks import (
    DEFAULT_BELT_RANKS,
    get_belt_rank,
    get_belt_ranks,
    validate_belt_ranks,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOJODESK_CONFIG = os.path.join(REPO_ROOT, 'instances', 'dojodesk', 'config.json')
KYU = {'id': '9kyu', 'label': '9 Kyu', 'belt': 'white'}
DAN = {'id': '1dan', 'label': 'Shodan', 'belt': 'black'}


def _fresh_tenant(slug):
    from database import open_platform_db
    db = open_platform_db()
    row = dict(db.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone())
    db.close()
    return row


def _write_vessel_config(tmp_root, slug, config):
    folder = os.path.join(tmp_root, 'instances', slug)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, 'config.json'), 'w', encoding='utf-8') as handle:
        json.dump(config, handle)


class TestValidate:
    def test_sorts_by_order_and_fills_missing_order(self):
        ranks = validate_belt_ranks([{**DAN, 'order': 5}, {**KYU, 'order': 1}])
        assert [r['id'] for r in ranks] == ['9kyu', '1dan']
        assert validate_belt_ranks([KYU, DAN])[1]['order'] == 2

    @pytest.mark.parametrize('bad', [[], None, 'white', [KYU, KYU],
                                     [{'id': 'x', 'label': 'X'}], [{**KYU, 'belt': ' '}], ['x']])
    def test_rejects_malformed(self, bad):
        with pytest.raises(ValueError):
            validate_belt_ranks(bad)


class TestGetBeltRanks:
    def test_default_when_runes_have_none(self, provisioned_vessel):
        tenant, _ = provisioned_vessel
        assert get_belt_ranks(tenant) == DEFAULT_BELT_RANKS
        assert get_belt_rank(tenant, 'black')['label'] == 'Black'
        assert get_belt_rank(tenant, '1dan') is None

    def test_reads_runes(self, provisioned_vessel):
        tenant, _ = provisioned_vessel
        update_tenant_config(tenant['vessel_slug'], {'belt_ranks': [DAN, KYU]})
        fresh = _fresh_tenant(tenant['vessel_slug'])
        assert [r['id'] for r in get_belt_ranks(fresh)] == ['1dan', '9kyu']
        assert get_belt_rank(fresh, '9kyu')['belt'] == 'white'


class TestDojoDeskConfig:
    def test_kyu_dan_list_is_valid_and_complete(self):
        with open(DOJODESK_CONFIG, encoding='utf-8') as handle:
            config = json.load(handle)
        ranks = validate_belt_ranks(config['belt_ranks'])
        assert [r['id'] for r in ranks][:1] + [r['id'] for r in ranks][-1:] == ['9kyu', '5dan']
        assert len(ranks) == 14
        assert {r['belt'] for r in ranks if r['kind'] == 'dan'} == {'black'}
        assert not any(str(r['belt']).startswith('#') for r in ranks)


class TestApplyVesselRunes:
    def _run(self, slug, dry_run):
        from scripts.apply_vessel_runes import apply_vessel_runes
        return apply_vessel_runes(slug, dry_run=dry_run)

    def test_dry_run_reports_and_writes_nothing(self, provisioned_vessel, seeded_platform):
        tenant, _ = provisioned_vessel
        slug = tenant['vessel_slug']
        _write_vessel_config(seeded_platform, slug, {
            'default_config': {'features': {'news': True}}, 'belt_ranks': [KYU, DAN]})
        changes = self._run(slug, dry_run=True)
        assert any('news' in line for line in changes)
        assert any('belt_ranks: 2 ranks' in line for line in changes)
        assert 'belt_ranks' not in get_tenant_config(_fresh_tenant(slug))

    def test_apply_merges_and_keeps_other_runes(self, provisioned_vessel, seeded_platform):
        tenant, _ = provisioned_vessel
        slug = tenant['vessel_slug']
        update_tenant_config(slug, {'api_keys': {'resend_api_key': 'kept'}})
        _write_vessel_config(seeded_platform, slug, {
            'default_config': {'features': {'news': True, 'google_drive_backup': True}},
            'belt_ranks': [KYU, DAN]})
        self._run(slug, dry_run=False)
        runes = get_tenant_config(_fresh_tenant(slug))
        assert runes['features']['news'] is True
        assert runes['features']['google_drive_backup'] is True
        assert runes['features']['client_crud'] is True  # untouched default
        assert runes['api_keys'] == {'resend_api_key': 'kept'}
        assert [r['id'] for r in runes['belt_ranks']] == ['9kyu', '1dan']
        assert self._run(slug, dry_run=False) == []  # second run: nothing to change

    def test_bad_grade_list_writes_nothing(self, provisioned_vessel, seeded_platform):
        tenant, _ = provisioned_vessel
        slug = tenant['vessel_slug']
        _write_vessel_config(seeded_platform, slug, {
            'default_config': {'features': {'news': True}}, 'belt_ranks': [KYU, KYU]})
        with pytest.raises(ValueError):
            self._run(slug, dry_run=False)
        assert 'news' not in get_tenant_config(_fresh_tenant(slug)).get('features', {})

    def test_unknown_vessel(self, seeded_platform):
        with pytest.raises(ValueError):
            self._run('nope', dry_run=True)
