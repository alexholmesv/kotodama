"""Tests for Challenges module: DB layer and API routes."""
import pytest


@pytest.fixture()
def app_ctx(flask_app):
    """DB helpers cache connections on flask.g, so DB-layer tests need an app context."""
    with flask_app.app_context():
        yield


def test_challenge_schema_bootstrap(app_ctx, provisioned_vessel):
    """Verify challenge schema is created on module enable."""
    tenant, prefix = provisioned_vessel

    # Import and run migrations
    from vessel_engine.modules.challenges import run_migrations
    run_migrations(tenant)

    # Verify tables exist
    from vessel_engine.db import _db, _p
    db = _db(tenant)
    p = _p(tenant)

    # Query table_info to verify schema
    tables = [
        f"{p}_challenges",
        f"{p}_challenge_acceptances",
        f"{p}_challenge_responses",
        f"{p}_challenge_ratings",
    ]

    for table in tables:
        result = db.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        assert result is not None, f"Table {table} not created"


def test_post_challenge(app_ctx, provisioned_vessel):
    """Test challenge posting (DB function)."""
    tenant, prefix = provisioned_vessel

    from vessel_engine.modules.challenges import run_migrations
    from vessel_engine.modules.challenges.db import post_challenge

    run_migrations(tenant)

    ch_id = post_challenge(
        tenant,
        title="Act silly for 30 seconds",
        description="Show us your silliest face",
        posted_by="teacher@test.local",
        posted_by_name="Mr. Smith",
        points=20,
        class_id="class_123",
    )

    assert ch_id is not None
    assert len(ch_id) > 0


def test_accept_and_submit_challenge(app_ctx, provisioned_vessel):
    """Test full challenge flow: post → accept → submit."""
    tenant, prefix = provisioned_vessel

    from vessel_engine.modules.challenges import run_migrations
    from vessel_engine.modules.challenges.db import (
        post_challenge,
        accept_challenge,
        submit_challenge_response,
    )

    run_migrations(tenant)

    # Post challenge
    ch_id = post_challenge(
        tenant,
        title="Test Challenge",
        description="Test",
        posted_by="teacher@test.local",
        posted_by_name="Teacher",
        points=20,
        class_id="",
    )

    # Accept challenge
    ok = accept_challenge(
        tenant,
        ch_id,
        "student@test.local",
        "Student Name",
    )
    assert ok is True

    # Submit response
    ok = submit_challenge_response(
        tenant,
        ch_id,
        "student@test.local",
        "Student Name",
        "Here is my response!",
    )
    assert ok is True


@pytest.mark.parametrize("feature_enabled, expected_status", [(True, 200), (False, 404)])
def test_api_challenge_pending_feature_gated(
    client, vessel_owner, provisioned_vessel, feature_enabled, expected_status
):
    """/api/challenge/pending is served when the feature is on and 404 when it is off."""
    from shared_backend.services.tenant_service import update_tenant_config

    tenant, _ = provisioned_vessel
    _, _, password = vessel_owner
    update_tenant_config(tenant['vessel_slug'], {"features": {"challenges": feature_enabled}})

    host = {'Host': tenant['subdomain']}
    client.post('/login', data={'email': 'owner@testschool.local', 'password': password}, headers=host)
    response = client.get('/api/challenge/pending', headers=host)
    assert response.status_code == expected_status


def test_challenges_module_enabled_in_registry():
    """Verify challenges module is registered in the module registry."""
    from vessel_engine.modules._registry import MODULES

    assert "challenges" in MODULES
    assert MODULES["challenges"]["name"] == "Challenges"
    assert MODULES["challenges"]["default_enabled"] is True


def test_challenges_module_imports():
    """Verify challenges module can be imported and exports correct symbols."""
    from vessel_engine.modules import challenges

    # Check module exports
    assert hasattr(challenges, 'MODULE_ID')
    assert challenges.MODULE_ID == 'challenges'
    assert hasattr(challenges, 'DEFAULT_CONFIG')
    assert hasattr(challenges, 'run_migrations')

    # Check DEFAULT_CONFIG has expected keys
    config = challenges.DEFAULT_CONFIG
    assert 'challenges_default_points' in config
    assert 'challenges_default_duration_hours' in config
    assert 'challenges_response_window_seconds' in config
