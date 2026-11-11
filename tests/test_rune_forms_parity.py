"""Every screen that edits a vessel's Runes must offer the same core Runes (and never reset hidden ones)."""
import re
from pathlib import Path

import pytest

from kotodama_admin.routes import CORE_RUNE_KEYS, _core_runes_from_form

TEMPLATES = Path(__file__).resolve().parent.parent / 'kotodama_admin' / 'templates'
PARTIAL = TEMPLATES / '_rune_toggles.html'


def test_partial_has_a_field_for_every_core_rune():
    html = PARTIAL.read_text()
    for key in CORE_RUNE_KEYS:
        assert f'name="{key}"' in html, f'{key} missing from the shared partial'
    assert 'name="core_runes_present"' in html


def test_there_is_only_one_runes_editor():
    """The Scrying Pool dialog is the single Runes editor; no second full-page editor may return."""
    assert not (TEMPLATES / 'inscribe_runes.html').exists()
    html = (TEMPLATES / 'base_admin.html').read_text()
    assert html.count("include '_rune_toggles.html'") == 2     # Conjure + Scrying Pool dialog
    assert "include '_rune_api_keys.html'" in html


def test_old_runes_page_redirects_into_the_dialog(authed_admin_client, provisioned_vessel):
    slug = provisioned_vessel[0]['vessel_slug']
    r = authed_admin_client.get(f'/test_admin/vessels/{slug}/inscribe')
    assert r.status_code == 302 and r.headers['Location'].endswith(f'inscribe={slug}')


def test_scrying_pool_dialog_offers_every_rune(authed_admin_client, provisioned_vessel):
    slug = provisioned_vessel[0]['vessel_slug']
    html = authed_admin_client.get('/test_admin/the_scrying_pool').get_data(as_text=True)
    dialog = html[html.index(f'id="inscribe-modal-{slug}"'):]
    for field in ('use_multirole_views', 'base_language', 'allow_multilang',
                  'api_key_resend_api_key', 'core_runes_present'):
        assert f'name="{field}"' in dialog, f'{field} missing from the Runes dialog'


def _fresh_config(tenant):
    # The tenant dict from the fixture is a stale snapshot; re-read the stored Runes.
    from shared_backend.services.superuser_service import get_tenant_by_slug
    from shared_backend.services.tenant_service import get_tenant_config
    return get_tenant_config(get_tenant_by_slug(tenant['vessel_slug']))


class _Form(dict):
    def get(self, k, d=None):
        return super().get(k, d)


def test_core_runes_from_form_reads_all_values():
    got = _core_runes_from_form(_Form(use_multirole_views='1', base_language='JA', allow_multilang='on'))
    assert got == {'use_multirole_views': True, 'base_language': 'ja', 'allow_multilang': True}


def test_core_runes_from_form_defaults_and_rejects_bad_language():
    got = _core_runes_from_form(_Form(base_language='not a code!'))
    assert got == {'use_multirole_views': False, 'base_language': 'en', 'allow_multilang': None}


def test_saving_a_form_without_core_runes_keeps_stored_values(authed_admin_client, provisioned_vessel, flask_app):
    from shared_backend.services.tenant_service import update_tenant_config
    tenant = provisioned_vessel[0]
    update_tenant_config(tenant['vessel_slug'], {'allow_multilang': True, 'base_language': 'ja',
                                                'use_multirole_views': True})
    authed_admin_client.post(f"/test_admin/vessels/{tenant['vessel_slug']}/inscribe", data={})
    cfg = _fresh_config(tenant)
    assert cfg['allow_multilang'] is True and cfg['base_language'] == 'ja' and cfg['use_multirole_views'] is True


def test_saving_with_core_runes_marker_applies_them(authed_admin_client, provisioned_vessel):
    tenant = provisioned_vessel[0]
    authed_admin_client.post(f"/test_admin/vessels/{tenant['vessel_slug']}/inscribe",
                             data={'core_runes_present': '1', 'allow_multilang': 'off', 'base_language': 'es'})
    cfg = _fresh_config(tenant)
    assert cfg['allow_multilang'] is False and cfg['base_language'] == 'es' and cfg['use_multirole_views'] is False


def test_off_is_distinct_from_auto():
    assert _core_runes_from_form(_Form(allow_multilang='off'))['allow_multilang'] is False
    assert _core_runes_from_form(_Form(allow_multilang='auto'))['allow_multilang'] is None


def test_conjure_defaults_to_multirole_on_and_auto_language():
    html = (TEMPLATES / 'base_admin.html').read_text()
    assert "{% set rune_cfg = {'use_multirole_views': True" in html and "'allow_multilang': none" in html


@pytest.mark.parametrize('forced, locales, expected', [
    (None, ['en', 'ja'], True),     # auto + 2 languages -> shown
    (None, ['en'], False),          # auto + 1 language -> hidden
    (True, ['en'], True),           # forced on
    (False, ['en', 'ja'], False),   # forced off wins over auto
])
def test_language_switcher_flag(forced, locales, expected):
    from vessel_engine.renderer import language_switcher_enabled
    assert language_switcher_enabled(forced, locales) is expected


def test_language_select_sits_inside_a_styled_field_wrapper():
    """kotodama.css only styles selects inside .field; a bare select shows the browser default."""
    html = PARTIAL.read_text()
    before = html[:html.index('<select name="allow_multilang"')]
    assert before.rstrip().endswith('>') and before.rfind('class="field"') > before.rfind('</div>')
