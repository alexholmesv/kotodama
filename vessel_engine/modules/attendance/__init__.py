"""Feature module: attendance.

Database functions, routes, and tests for the Attendance feature.
"""
MODULE_ID = "attendance"

DEFAULT_CONFIG = {
    # Add feature-specific Rune keys here.
    # Example:
    # "max_concurrent_challenges": 5,
}


def run_migrations(tenant):
    """Run any schema setup for this module on a tenant.

    Called when the module is enabled via enable_module.py.
    Use this to create tables, indexes, or seed data.

    Args:
        tenant: vessel dict
    """
    # TODO: implement schema setup if needed
    pass
