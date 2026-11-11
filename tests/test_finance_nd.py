"""Finances ND home: class/roster/session payload."""
import pytest

from vessel_engine.db import _db, _p
from vessel_engine.db.finance_nd import nd_classes


@pytest.fixture()
def tenant(provisioned_vessel, flask_app):
    t, _ = provisioned_vessel
    ctx = flask_app.app_context(); ctx.push()
    p, d = _p(t), _db(t)
    d.execute(f"INSERT INTO {p}_classes (id, name, fee) VALUES ('c1', 'Class One', '¥3,000')")
    d.execute(f"INSERT INTO {p}_classes (id, name, fee) VALUES ('c2', 'Class Two', '')")
    for i, n in enumerate(('amy', 'bob')):
        d.execute(f"INSERT INTO {p}_clients (id, full_name, email) VALUES (?,?,?)", (f'cl{i}', n.title(), f'{n}@x.test'))
        d.execute(f"INSERT INTO {p}_enrollments (id, client_id, class_id) VALUES (?,?,?)", (f'e{i}', f'cl{i}', 'c1'))
    d.execute(f"UPDATE {p}_clients SET is_active = 0 WHERE id = 'cl1'")      # inactive students are left out
    d.commit()
    yield t
    ctx.pop()


def test_nd_classes_payload(tenant):
    out = {c['id']: c for c in nd_classes(tenant, '2026-11-09')}
    assert out['c1']['fee'] == 3000.0 and out['c2']['fee'] == 0.0
    assert [s['name'] for s in out['c1']['students']] == ['Amy']
    assert out['c2']['students'] == [] and out['c1']['sessions'] == []
