"""Routes for Attendance feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('attendance') decorator.
"""
from flask import g
from vessel_engine.modules import require_feature


# TODO: Add route handlers here.
# Pattern:
#   @vessel_bp.route('/items')
#   @require_feature('attendance')
#   def items():
#       """List all items."""
#       return render_template('items.html', items=[])
