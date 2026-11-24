"""The single entry point the roll-call code calls after it records a counted mark."""
import logging

import vessel_engine.modules._registry as registry
from vessel_engine.modules.showcases.config import MODULE_ID

logger = logging.getLogger(__name__)


def after_roll_call(tenant: dict, client_id: str, class_id: str | None, day: str) -> None:
    """Run showcase awards when the module is on. Never raises: roll call must not fail because of it."""
    if not class_id or not registry.feature_enabled(tenant, MODULE_ID):
        return
    try:
        from vessel_engine.modules.showcases.service import process_roll_call
        process_roll_call(tenant, client_id, class_id, day)
    except Exception:  # noqa: BLE001 - deliberate: a showcase problem must never lose an attendance mark
        logger.exception("showcases: awards failed for client=%s class=%s day=%s", client_id, class_id, day)
