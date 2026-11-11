"""Share the platform/vessel fixtures with per-module tests.

pytest only exposes tests/conftest.py to files under tests/, so module tests living in
vessel_engine/modules/<name>/tests/ re-export the fixtures they need from here.
"""
from tests.conftest import (  # noqa: F401  (imported so pytest registers them as fixtures)
    client,
    flask_app,
    provisioned_vessel,
    seeded_platform,
    tmp_env,
    vessel_owner,
)
