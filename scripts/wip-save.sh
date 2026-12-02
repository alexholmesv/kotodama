#!/usr/bin/env bash
# wip-save.sh — snapshot unfinished work to the branch wip/<machine> (parent, bigyes, improvazilla).
#
# Safe by design: it never touches your working tree, your index, your current branch or staging.
# It builds a snapshot commit from a temporary index and pushes ONLY wip/<machine> (force: that
# branch belongs to this Mac alone). Run every few minutes by launchd (install-wip-agent.sh).
# Skips quietly when git is busy (lock, rebase, merge) or the network is down.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MACHINE_FILE="${KOTODAMA_MACHINE_FILE:-$HOME/.kotodama-machine}"
LOG="${KOTODAMA_WIP_LOG:-$HOME/Library/Logs/kotodama-wip.log}"
REPOS=(. instances/bigyes instances/improvazilla)
# Local-only folders that are not in .gitignore and must never travel.
EXCLUDES=(':(exclude)sites' ':(exclude)Claude outputs' ':(exclude)_sync_tmp_dir'
          ':(exclude)pending_vessel_assets' ':(exclude).fuse_hidden*'
          ':(exclude)*.db-shm' ':(exclude)*.db-wal' ':(exclude)*.db-journal'
          ':(exclude)scripts/.seed_promotions_state.json')   # per-Mac seed_promotions.py state

mkdir -p "$(dirname "$LOG")"
log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

[ -s "$MACHINE_FILE" ] || { log "no machine marker at $MACHINE_FILE; run scripts/install-wip-agent.sh"; exit 0; }
M="$(tr -d '[:space:]' < "$MACHINE_FILE")"
case "$M" in *[!a-z0-9_-]*|"") log "bad machine name '$M'"; exit 0 ;; esac
BRANCH="wip/$M"
export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=15"

save_repo() {
    local rel="$1" dir="$ROOT/$1"
    [ -e "$dir/.git" ] || { log "$rel: not initialized, skipped"; return; }
    cd "$dir" || return
    local gd; gd="$(git rev-parse --absolute-git-dir)"
    if [ -e "$gd/index.lock" ] || [ -d "$gd/rebase-merge" ] || [ -d "$gd/rebase-apply" ] \
       || [ -e "$gd/MERGE_HEAD" ] || [ -e "$gd/CHERRY_PICK_HEAD" ]; then
        log "$rel: git busy, skipped"; return
    fi
    git rev-parse -q --verify HEAD >/dev/null || { log "$rel: no HEAD, skipped"; return; }

    # Snapshot the working tree with a throwaway index (the real index is never read or written).
    local tmp; tmp="$(mktemp -u "${TMPDIR:-/tmp}/kotodama-wip-index.XXXXXX")"
    local tree
    tree="$(GIT_INDEX_FILE="$tmp" bash -c 'git read-tree HEAD && git add -A -- . "${@}" && git write-tree' _ "${EXCLUDES[@]}" 2>>"$LOG")"
    rm -f "$tmp"
    [ -n "$tree" ] || { log "$rel: snapshot failed"; return; }

    local head head_tree ref old old_tree old_parent new pushed
    head="$(git rev-parse HEAD)"
    head_tree="$(git rev-parse 'HEAD^{tree}')"
    ref="refs/heads/$BRANCH"
    old="$(git rev-parse -q --verify "$ref" || true)"
    pushed="$(git rev-parse -q --verify refs/kotodama/wip-pushed || true)"

    if [ "$tree" = "$head_tree" ]; then
        new="$head"                       # nothing unfinished: branch just marks HEAD
    elif [ -n "$old" ] && [ "$(git rev-parse "$old^{tree}")" = "$tree" ] \
         && [ "$(git rev-parse -q --verify "$old^" || true)" = "$head" ]; then
        new="$old"                        # same snapshot as last time
    else
        export GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-$(git config user.name || echo kotodama-wip)}"
        export GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-$(git config user.email || echo wip@localhost)}"
        export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
        new="$(git commit-tree "$tree" -p "$head" -m "wip($M): snapshot $(date '+%F %T')")" \
            || { log "$rel: commit-tree failed"; return; }
    fi

    if [ "$new" = "$old" ] && [ "$new" = "$pushed" ]; then return; fi   # nothing new, already pushed
    git update-ref "$ref" "$new"
    if git push --no-verify -q --force origin "$ref:$ref" 2>>"$LOG"; then
        git update-ref refs/kotodama/wip-pushed "$new"
        log "$rel: pushed $BRANCH @ ${new:0:7}"
    else
        log "$rel: push failed (offline or SSH key not loaded); will retry"
    fi
}

for r in "${REPOS[@]}"; do ( save_repo "$r" ); done
exit 0
