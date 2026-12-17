"""Faithful DojoDesk port (2026-12-16): the archetype-templates switch and the dojo dashboard data."""
import pytest

from vessel_engine.dojo_dashboard import _grade

HOST = {'Host': 'testschool.localhost'}
OWNER_EMAIL = 'owner@testschool.local'


@pytest.fixture()
def owner_client(client, vessel_owner):
    client.post('/login', data={'email': OWNER_EMAIL, 'password': vessel_owner[2]}, headers=HOST)
    return client


def _set_runes(flask_app, slug, **updates):
    from shared_backend.services.tenant_service import update_tenant_config
    with flask_app.app_context():
        update_tenant_config(slug, updates)


class TestArchetypeTemplatesSwitch:
    def test_on_by_default_shared_page_renders(self, owner_client):
        assert owner_client.get('/students', headers=HOST).status_code == 200

    def test_off_unported_page_is_404(self, owner_client, flask_app, provisioned_vessel):
        _set_runes(flask_app, provisioned_vessel[0]['vessel_slug'], archetype_templates=False)
        assert owner_client.get('/students', headers=HOST).status_code == 404


class TestGrade:
    RANK_KYU = {'id': '5kyu', 'label': '5 Kyu', 'kind': 'kyu', 'order': 5, 'belt': 'blue'}
    RANK_DAN = {'id': '3dan', 'label': 'Sandan', 'kind': 'dan', 'order': 12, 'belt': 'black'}
    PROMO = {'to_belt': '5kyu', 'promoted_at': '2026-11-02 18:00:00', 'instructor': 'Sensei Ito'}

    def test_no_promotion_means_no_grade(self):
        assert _grade(self.RANK_KYU, None) is None and _grade(None, self.PROMO) is None

    def test_kyu_grade(self):
        grade = _grade(self.RANK_KYU, self.PROMO)
        assert grade == {'id': '5kyu', 'label': '5 Kyu', 'belt': 'blue', 'is_dan': False, 'dan_num': 0,
                         'awarded_at': '2026-11-02', 'awarded_by': 'Sensei Ito'}

    def test_dan_grade_counts_stripes(self):
        grade = _grade(self.RANK_DAN, {**self.PROMO, 'to_belt': '3dan'})
        assert grade['is_dan'] and grade['dan_num'] == 3
