#!/usr/bin/env python3
"""Scaffold a new feature module with standard directory structure.

Creates vessel_engine/modules/<module_id>/ with:
  __init__.py        — MODULE_ID, DEFAULT_CONFIG
  db.py              — database functions (empty template)
  routes.py          — route handlers (empty template)
  tests/test_db.py   — database unit tests (empty template)
  tests/test_routes.py — route tests (empty template)
  MODULE.md          — feature documentation (empty template)

Usage:
  python scripts/scaffold_module.py messaging
  python scripts/scaffold_module.py challenges
"""
import sys
import os
from pathlib import Path


# ── Templates ──────────────────────────────────────────────────────────────

TEMPLATE_INIT = '''"""Feature module: {module_id}.

Database functions, routes, and tests for the {module_name} feature.
"""
MODULE_ID = "{module_id}"

DEFAULT_CONFIG = {{
    # Add feature-specific Rune keys here.
    # Example:
    # "max_concurrent_challenges": 5,
}}


def run_migrations(tenant):
    """Run any schema setup for this module on a tenant.

    Called when the module is enabled via enable_module.py.
    Use this to create tables, indexes, or seed data.

    Args:
        tenant: vessel dict
    """
    # TODO: implement schema setup if needed
    pass
'''

TEMPLATE_DB = '''"""Database layer for {module_name} feature.

All vessel-scoped DB queries for this module.
"""


# ── {module_name} DB Helpers ──────────────────────────────────────────────


# TODO: Add database query functions here.
# Pattern:
#   def get_items(tenant):
#       """Return all items for this vessel."""
#       pass
'''

TEMPLATE_ROUTES = '''"""Routes for {module_name} feature.

All HTTP endpoints for this module are registered here.
Routes are gated by @require_feature('{module_id}') decorator.
"""
from flask import g
from vessel_engine.modules import require_feature


# TODO: Add route handlers here.
# Pattern:
#   @vessel_bp.route('/items')
#   @require_feature('{module_id}')
#   def items():
#       \"\"\"List all items.\"\"\"
#       return render_template('items.html', items=[])
'''

TEMPLATE_TEST_DB = '''"""Tests for {module_name} database layer."""
import pytest


class Test{module_class}DB:
    """Database query tests for {module_name}."""

    def test_placeholder(self):
        """Placeholder test — replace with real tests."""
        assert True
'''

TEMPLATE_TEST_ROUTES = '''"""Tests for {module_name} routes."""
import pytest


class Test{module_class}Routes:
    """Route handler tests for {module_name}."""

    def test_placeholder(self):
        """Placeholder test — replace with real tests."""
        assert True
'''

TEMPLATE_MODULE_MD = '''# {module_name} Module

## Overview

Feature module for **{module_name}**.

## Configuration (Runes)

Add these keys to vessel Runes to control {module_name} behavior:

```json
{{
  "features": {{
    "{module_id}": true
  }},
  "{module_id}_config": {{
    # Add module-specific settings here
  }}
}}
```

## Database Schema

<!-- Describe any tables, columns, or relationships added by this module -->

## API Routes

<!-- Document all routes added by this module -->

## Usage Examples

<!-- Add examples of how to use this module -->

## Testing

Run tests for this module:

```bash
pytest vessel_engine/modules/{module_id}/tests/ -v
```
'''


def scaffold(module_id: str):
    """Create module directory structure.

    Args:
        module_id: unique module identifier (e.g. 'messaging', 'challenges')

    Raises:
        FileExistsError: if module directory already exists
        ValueError: if module_id is invalid
    """
    # Validate module_id
    if not module_id or not module_id.replace('_', '').isalnum():
        raise ValueError(f"Invalid module_id: {module_id}")

    # Build paths
    modules_dir = Path(__file__).parent.parent / "vessel_engine" / "modules"
    module_dir = modules_dir / module_id

    if module_dir.exists():
        raise FileExistsError(f"Module directory already exists: {module_dir}")

    # Create directory structure
    module_dir.mkdir(parents=True, exist_ok=False)
    tests_dir = module_dir / "tests"
    tests_dir.mkdir(exist_ok=False)

    # Create __init__.py in tests/
    (tests_dir / "__init__.py").write_text("")

    # Format strings for templates
    module_name = " ".join(w.capitalize() for w in module_id.split("_"))
    module_class = "".join(w.capitalize() for w in module_id.split("_"))

    # Write files
    (module_dir / "__init__.py").write_text(
        TEMPLATE_INIT.format(module_id=module_id, module_name=module_name)
    )
    (module_dir / "db.py").write_text(
        TEMPLATE_DB.format(module_name=module_name)
    )
    (module_dir / "routes.py").write_text(
        TEMPLATE_ROUTES.format(module_id=module_id, module_name=module_name)
    )
    (tests_dir / "test_db.py").write_text(
        TEMPLATE_TEST_DB.format(module_class=module_class, module_name=module_name)
    )
    (tests_dir / "test_routes.py").write_text(
        TEMPLATE_TEST_ROUTES.format(module_class=module_class, module_name=module_name)
    )
    (module_dir / "MODULE.md").write_text(
        TEMPLATE_MODULE_MD.format(module_id=module_id, module_name=module_name)
    )

    print(f"✓ Scaffolded module: {module_dir}")
    print(f"  __init__.py, db.py, routes.py, MODULE.md")
    print(f"  tests/test_db.py, tests/test_routes.py")
    return module_dir


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    module_id = sys.argv[1]
    try:
        scaffold(module_id)
    except (FileExistsError, ValueError) as e:
        print(f"✗ {e}", file=sys.stderr)
        sys.exit(1)
