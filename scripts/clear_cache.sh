#!/bin/bash
# =============================================================================
# Kotodama — Clean-state boot script
# Purges ALL Python bytecode caches across the parent repo AND all submodules
# under instances/. Run before restarting the server when changes won't stick.
# =============================================================================
set -euo pipefail

echo "=== Purging Python bytecode caches ==="

# Parent repo
find . -maxdepth 1 -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -maxdepth 1 -type f -name "*.pyc" -delete 2>/dev/null || true
find kotodama_admin -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find vessel_engine -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find shared_backend -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find scripts -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find tests -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

# Submodule directories under instances/
echo "  ── Scanning instances/ submodules ──"
for vessel_dir in instances/*/; do
    slug=$(basename "$vessel_dir")
    # Only process directories that look like vessel folders (skip .gitkeep etc.)
    if [ -d "$vessel_dir" ] && [ "$slug" != "." ] && [ "$slug" != ".." ]; then
        echo "     Clearing $vessel_dir"
        find "$vessel_dir" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
        find "$vessel_dir" -type f -name "*.pyc" -delete 2>/dev/null || true
    fi
done

echo "=== Done. Python bytecode cleared. ==="
echo "Now start the server:"
echo "  source venv/bin/activate"
echo "  python3 app.py"