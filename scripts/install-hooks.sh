#!/usr/bin/env bash
# =============================================================================
# install-hooks.sh — Install git hooks into .git/hooks/
#
# Run once after cloning, and any time hooks are updated:
#   bash scripts/install-hooks.sh
#
# Hooks installed:
#   pre-push — blocks pushing the parent if any submodule SHA is not yet
#              on its remote. Prevents Render deploy failures from unresolvable
#              submodule pointers.
# =============================================================================

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOKS_SRC="$REPO_ROOT/scripts/hooks"
HOOKS_DST="$REPO_ROOT/.git/hooks"

echo "=== Installing Kotodama git hooks ==="

for hook in "$HOOKS_SRC"/*; do
    name=$(basename "$hook")
    dst="$HOOKS_DST/$name"
    cp "$hook" "$dst"
    chmod +x "$dst"
    echo "  installed: .git/hooks/$name"
done

echo ""
echo "Done. Hooks active for this repo."
