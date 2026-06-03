#!/usr/bin/env bash
# =============================================================================
# Kotodama — Production Push Script
# Usage:
#   bash scripts/push_production.sh <target> [commit message]
#
# Targets:
#   bigyes | dojodesk | rayfitness | <any vessel slug>
#       → commits and pushes only that vessel's submodule repo.
#         The platform repo is NOT touched; no Render redeploy occurs.
#
#   kotodama
#       → commits and pushes the platform repo (main).
#         This triggers a Render redeploy and brief service restart.
#
# Examples:
#   bash scripts/push_production.sh bigyes
#   bash scripts/push_production.sh bigyes "feat: update schedule template"
#   bash scripts/push_production.sh kotodama
#   bash scripts/push_production.sh kotodama "fix: resolve tenant routing edge case"
# =============================================================================
set -euo pipefail

TARGET="${1:-}"
MSG="${2:-}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ -z "$TARGET" ]; then
    echo "Error: no target specified."
    echo "Usage: bash scripts/push_production.sh <vessel-slug|kotodama> [commit message]"
    exit 1
fi

# ---------------------------------------------------------------------------
# Helper: stage all changes, commit if anything is dirty, then push
# ---------------------------------------------------------------------------
commit_and_push() {
    local dir="$1"
    local label="$2"
    local default_msg="$3"
    local message="${MSG:-$default_msg}"

    cd "$dir"

    if git diff --quiet && git diff --cached --quiet; then
        echo "[push] No changes in ${label}. Nothing to commit."
    else
        git add -A
        git commit -m "$message"
        echo "[push] Committed: ${message}"
    fi

    git push origin main
    echo "[push] ✓ ${label} pushed to origin/main"
}

# ---------------------------------------------------------------------------
# Route by target
# ---------------------------------------------------------------------------
if [ "$TARGET" = "kotodama" ]; then
    echo "[push] Target: kotodama platform (triggers Render redeploy)"
    commit_and_push \
        "$REPO_ROOT" \
        "kotodama" \
        "chore: platform update $(date '+%Y-%m-%d %H:%M')"

    echo ""
    echo "[push] Render redeploy triggered. Monitor at:"
    echo "       https://dashboard.render.com"

else
    VESSEL_DIR="${REPO_ROOT}/instances/${TARGET}"

    if [ ! -d "$VESSEL_DIR" ]; then
        echo "Error: vessel '${TARGET}' not found at ${VESSEL_DIR}"
        echo "Available vessels: $(ls "${REPO_ROOT}/instances/")"
        exit 1
    fi

    echo "[push] Target: vessel '${TARGET}' (no platform restart)"
    commit_and_push \
        "$VESSEL_DIR" \
        "vessel/${TARGET}" \
        "vessel(${TARGET}): update $(date '+%Y-%m-%d %H:%M')"

    # Update the submodule pointer in the platform repo (silent — no Render trigger)
    cd "$REPO_ROOT"
    if ! git diff --quiet -- "instances/${TARGET}"; then
        git add "instances/${TARGET}"
        git commit -m "vessel(${TARGET}): advance submodule pointer"
        echo "[push] Submodule pointer updated in platform repo"
    fi
fi
