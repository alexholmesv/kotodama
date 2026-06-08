#!/usr/bin/env bash
# =============================================================================
# git-clean.sh — Stop Spotlight indexing .git, kill git maintenance, purge locks
#
# Run at the start of every session (required by GIT_WORKFLOW.md).
# Also run any time you see "fatal: Unable to create '...index.lock'"
#
# Usage (from kotodama root):
#   bash scripts/git-clean.sh
# =============================================================================

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== Kotodama git-clean ==="
echo "Repo: $REPO_ROOT"
echo ""

# ---------------------------------------------------------------------------
# Step 1 — Drop .metadata_never_index in every .git dir so Spotlight stops
#           opening file handles there. This is the root cause of index.lock
#           collisions: mds_stores reads every git object and holds the lock.
# ---------------------------------------------------------------------------
echo ">> Blocking Spotlight from .git directories..."

stamp_spotlight() {
    local dir="$1"
    if [ -d "$dir" ] && [ ! -f "$dir/.metadata_never_index" ]; then
        touch "$dir/.metadata_never_index"
        echo "   stamped: ${dir#"$REPO_ROOT/"}"
    fi
}

stamp_spotlight "$REPO_ROOT/.git"
stamp_spotlight "$REPO_ROOT/.git/modules"

for module_dir in "$REPO_ROOT"/.git/modules/instances/*/; do
    stamp_spotlight "$module_dir"
done

# Also stamp the actual working-tree .git dirs if they exist as directories
for vessel_dir in "$REPO_ROOT"/instances/*/; do
    if [ -d "$vessel_dir/.git" ]; then
        stamp_spotlight "$vessel_dir/.git"
    fi
done

# Tell macOS to re-evaluate the privacy settings immediately
if command -v mdutil &>/dev/null; then
    mdutil -E "$REPO_ROOT" &>/dev/null || true
fi

# ---------------------------------------------------------------------------
# Step 2 — Kill any process holding open files in .git (Spotlight, git gc)
# ---------------------------------------------------------------------------
echo ""
echo ">> Killing processes with open handles in .git/ ..."
KILLED=0

if command -v lsof &>/dev/null; then
    # Get unique PIDs with open files under .git, excluding ourselves
    SELF=$$
    while IFS= read -r PID; do
        [ -z "$PID" ] || [ "$PID" = "$SELF" ] && continue
        PROC=$(ps -p "$PID" -o comm= 2>/dev/null || echo "unknown")
        echo "   killing PID $PID ($PROC)"
        kill -9 "$PID" 2>/dev/null && ((KILLED++)) || true
    done < <(lsof +D "$REPO_ROOT/.git" 2>/dev/null \
        | awk 'NR>1 {print $2}' \
        | sort -u)
fi

# Belt-and-suspenders: also kill by name
for PATTERN in "git maintenance" "git gc" "git fetch" "mds_stores" "mdworker"; do
    while IFS= read -r PID; do
        [ -z "$PID" ] && continue
        echo "   killing PID $PID ($PATTERN)"
        kill -9 "$PID" 2>/dev/null && ((KILLED++)) || true
    done < <(pgrep -f "$PATTERN" 2>/dev/null || true)
done

[ "$KILLED" -eq 0 ] && echo "   none found" || echo "   killed $KILLED process(es)"
sleep 1

# ---------------------------------------------------------------------------
# Step 3 — Disable git auto-maintenance and gc so they don't restart
# ---------------------------------------------------------------------------
echo ""
echo ">> Disabling git auto-maintenance and gc..."
git config --global maintenance.auto false 2>/dev/null || true
git config --global gc.auto 0            2>/dev/null || true
git -C "$REPO_ROOT" config maintenance.auto false 2>/dev/null || true
git -C "$REPO_ROOT" config gc.auto 0            2>/dev/null || true

for VESSEL_DIR in "$REPO_ROOT"/instances/*/; do
    if [ -d "$VESSEL_DIR/.git" ]; then
        SLUG=$(basename "$VESSEL_DIR")
        git -C "$VESSEL_DIR" config maintenance.auto false 2>/dev/null || true
        git -C "$VESSEL_DIR" config gc.auto 0            2>/dev/null || true
        echo "   $SLUG: done"
    fi
done

# ---------------------------------------------------------------------------
# Step 4 — Remove every *.lock file with retry
# ---------------------------------------------------------------------------
echo ""
echo ">> Removing lock files..."
TOTAL=0

for attempt in 1 2 3; do
    LOCKS=$(find "$REPO_ROOT/.git" -name "*.lock" 2>/dev/null)
    [ -z "$LOCKS" ] && break
    while IFS= read -r lockfile; do
        echo "   [attempt $attempt] ${lockfile#"$REPO_ROOT/"}"
        rm -f "$lockfile" 2>/dev/null && ((TOTAL++)) || true
    done <<< "$LOCKS"
    sleep 0.5
done

REMAINING=$(find "$REPO_ROOT/.git" -name "*.lock" 2>/dev/null | wc -l | tr -d ' ')
if [ "$REMAINING" -gt 0 ]; then
    echo ""
    echo "WARNING: $REMAINING lock(s) still present. Run with sudo if needed:"
    echo "  sudo find $REPO_ROOT/.git -name '*.lock' -delete"
else
    [ "$TOTAL" -eq 0 ] && echo "   none found" || echo "   removed $TOTAL lock(s)"
fi

# ---------------------------------------------------------------------------
# Step 5 — Ensure pre-push hook is installed
# ---------------------------------------------------------------------------
echo ""
echo ">> Checking git hooks..."
HOOK_SRC="$REPO_ROOT/scripts/hooks/pre-push"
HOOK_DST="$REPO_ROOT/.git/hooks/pre-push"
if [ -f "$HOOK_SRC" ]; then
    if [ ! -f "$HOOK_DST" ] || ! diff -q "$HOOK_SRC" "$HOOK_DST" &>/dev/null; then
        cp "$HOOK_SRC" "$HOOK_DST"
        chmod +x "$HOOK_DST"
        echo "   pre-push hook installed/updated"
    else
        echo "   pre-push hook up to date"
    fi
fi

# ---------------------------------------------------------------------------
# Step 6 — Status
# ---------------------------------------------------------------------------
echo ""
echo ">> Submodule status:"
git -C "$REPO_ROOT" submodule status

echo ""
echo ">> Git status:"
GIT_OPTIONAL_LOCKS=0 git -C "$REPO_ROOT" status
echo ""
echo "=== Clean. Ready to work. ==="
