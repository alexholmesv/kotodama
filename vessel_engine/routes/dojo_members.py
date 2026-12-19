"""vessel_engine/routes/dojo_members.py — member actions in a dojo vessel (Phase 22.2.2).

  POST /members/<id>/active -> form field active=1|0; back to the members list

The list itself is GET /members (routes/roster.py), which hands dojo vessels to vessel_engine/dojo_members.py.
"""
from flask import abort, g

from vessel_engine.auth import require_sm_access
from vessel_engine.dojo_members import set_member_active
from vessel_engine.routes import vessel_bp


@vessel_bp.route('/members/<client_id>/active', methods=['POST'])
@require_sm_access
def dojo_member_active(client_id):
    """Mark a dojo member active or inactive."""
    if g.tenant.get('elemental_affinity') != 'dojo':
        abort(404)
    return set_member_active(client_id)
