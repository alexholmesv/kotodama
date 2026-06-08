#!/usr/bin/env bash
# =============================================================================
# git-session.sh — Source this to set a lock-safe git environment
#
# Usage: source scripts/git-session.sh
#        (Note: source, not bash — it sets env vars in your current shell)
#
# After sourcing, all git commands in this terminal session will:
#   - Skip advisory (optional) locks on read operations
#   - Not trigger background maintenance
# =============================================================================

export GIT_OPTIONAL_LOCKS=0

echo "GIT_OPTIONAL_LOCKS=0 set for this session."
echo "All git read operations will skip advisory locks."
