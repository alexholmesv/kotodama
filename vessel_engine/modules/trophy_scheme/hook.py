"""Entry points other code calls. Both are no-ops unless the trophy_scheme module is enabled."""
import logging

import vessel_engine.modules._registry as registry
from vessel_engine.modules.trophy_scheme.config import MODULE_ID

logger = logging.getLogger(__name__)


def award_if_enabled(tenant: dict, client_email: str) -> list[dict] | None:
    """Used by the shared trophy function: None means "scheme off, run the classic trophies".

    When on, the scheme replaces the classic trophy loop entirely (so a trophy is never
    awarded twice, once without points). Never raises.
    """
    if not registry.feature_enabled(tenant, MODULE_ID):
        return None
    try:
        from database import fetch_one
        from vessel_engine.db._helpers import _db, _p
        from vessel_engine.modules.trophy_scheme.service import award_trophies
        row = fetch_one(f"SELECT id FROM {_p(tenant)}_clients WHERE email = ?", (client_email,), db=_db(tenant))
        return award_trophies(tenant, row["id"]) if row else []
    except Exception:  # noqa: BLE001 - trophies must never break the page or action that triggered them
        logger.exception("trophy_scheme: awarding failed for %s", client_email)
        return []


def after_roll_call(tenant: dict, client_id: str) -> None:
    """Evaluate trophies after a counted attendance mark. Never raises: roll call must not fail because of it."""
    if not registry.feature_enabled(tenant, MODULE_ID):
        return
    try:
        from vessel_engine.modules.trophy_scheme.service import award_trophies
        award_trophies(tenant, client_id)
    except Exception:  # noqa: BLE001
        logger.exception("trophy_scheme: awards failed after roll call for client=%s", client_id)
