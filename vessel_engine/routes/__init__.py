"""vessel_engine/routes/__init__.py — Route package entry point.

Defines the single ``vessel_bp`` Blueprint shared by all sub-modules, registers
the ``require_active_vessel`` before-request hook, then imports each sub-module
to trigger route registration.

Import order matters:
  1. vessel_bp must be defined BEFORE sub-module imports.
  2. Sub-module imports at the bottom trigger each module's @vessel_bp.route
     decorators, registering routes on the Blueprint.
  3. app.py does ``from vessel_engine.routes import vessel_bp`` — this file
     is the authoritative source of that name.
"""

from flask import Blueprint, abort, g

vessel_bp = Blueprint('vessel', __name__)


@vessel_bp.before_request
def require_active_vessel():
    """Abort 404 if no tenant was resolved for this request.

    The vessel middleware (in app.py before_request) sets g.tenant for every
    request that matches a known vessel slug or custom domain.  Any request
    that slips through without a tenant (e.g. direct IP access) is rejected
    here before reaching any route handler.
    """
    if not getattr(g, 'tenant', None):
        abort(404)


@vessel_bp.before_request
def enforce_role_preview():
    """ImprovazApp: while an owner/stage manager previews Teacher or Student, only that role's pages open.

    The preview role lives in session['vessel_active_role'] (set only by /switch-role, which itself
    requires owner/stage-manager). API calls are untouched so page scripts keep working.
    """
    from flask import redirect, request, session
    from vessel_engine.routes._helpers import preview_redirect
    if request.method != 'GET' or (getattr(g, 'tenant', None) or {}).get('vessel_slug') != 'improvazilla':
        return None
    target = preview_redirect(session.get('vessel_active_role') or '', request.path)
    return redirect(target) if target else None


# ---------------------------------------------------------------------------
# Sub-module imports — MUST come after vessel_bp is defined.
# Each import executes the module's top-level @vessel_bp.route decorators,
# registering routes on the shared Blueprint.
# ---------------------------------------------------------------------------
from vessel_engine.routes import (  # noqa: E402, F401
    auth,
    roster,
    roster_io,
    meetup_signups,
    class_summary,
    attendance_sheet,
    my_attendance,
    class_payments,
    enrollments,
    scene_library,
    schedule,
    finance,
    comms,
    settings,
    bigyes,
    accessibility,
    dev_login,
)

# ---------------------------------------------------------------------------
# Feature module imports — register HTTP endpoints for modular features.
# Each module's __init__.py imports its routes, which register @vessel_bp.route
# decorators.
# ---------------------------------------------------------------------------
import vessel_engine.modules.challenges  # noqa: E402, F401
import vessel_engine.modules.trophies    # noqa: E402, F401
import vessel_engine.modules.shifts      # noqa: E402, F401
import vessel_engine.modules.class_tracker  # noqa: E402, F401
import vessel_engine.modules.shows       # noqa: E402, F401
import vessel_engine.modules.showcases   # noqa: E402, F401
import vessel_engine.modules.promotions  # noqa: E402, F401
import vessel_engine.modules.trophy_scheme  # noqa: E402, F401
import vessel_engine.modules.self_checkin  # noqa: E402, F401
import vessel_engine.modules.multi_branch  # noqa: E402, F401
import vessel_engine.modules.confessions  # noqa: E402, F401
