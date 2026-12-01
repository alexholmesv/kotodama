#!/usr/bin/env bash
# setup_mac_clone.sh — fresh Kotodama clone outside iCloud, plus the local-only files.
# Usage (once per Mac, from the OLD iCloud folder): bash scripts/setup_mac_clone.sh
# The old folder is only read. Nothing in it is changed or deleted.
set -euo pipefail

OLD="$(cd "$(dirname "$0")/.." && pwd)"
NEW="${KOTODAMA_NEW:-$HOME/Developer/kotodama}"

stop() { echo "STOP: $1"; exit 1; }

check_ready() {
    [ ! -e "$NEW" ] || stop "$NEW already exists. Nothing was changed."
    if lsof -nP -iTCP:5004 -sTCP:LISTEN >/dev/null 2>&1; then
        stop "the local server is running on port 5004. Stop it with Ctrl+C, then run this again."
    fi
    local reply
    reply="$(/usr/bin/ssh -T git@github.com 2>&1 || true)"
    case "$reply" in
        *"successfully authenticated"*) ;;
        *) stop "GitHub SSH is not working on this Mac: $reply" ;;
    esac
}

clone_repo() {
    git config --global url."git@github.com:alexholmesv/".insteadOf "https://github.com/alexholmesv/"
    mkdir -p "$(dirname "$NEW")"
    git clone --branch staging git@github.com:alexholmesv/kotodama.git "$NEW"
    git -C "$NEW" submodule update --init --recursive
    git -C "$NEW/instances/improvazilla" checkout staging
    git -C "$NEW/instances/bigyes" checkout staging
    local repo
    for repo in . instances/improvazilla instances/bigyes instances/dojodesk instances/rayfitness; do
        echo "checking $repo"
        git -C "$NEW/$repo" fsck --connectivity-only --no-progress
    done
    cp "$NEW/scripts/hooks/pre-push" "$NEW/.git/hooks/pre-push"
    chmod +x "$NEW/.git/hooks/pre-push"
}

copy_item() {
    local item="$1"
    [ -e "$OLD/$item" ] || return 0
    mkdir -p "$NEW/$(dirname "$item")"
    cp -Rp "$OLD/$item" "$NEW/$(dirname "$item")/"
    echo "copied: $item"
}

copy_local_files() {
    local item
    cd "$OLD"
    shopt -s nullglob
    for item in kotodama.db* instances/*/*.db instances/*/*.db-wal instances/*/*.db-shm; do
        copy_item "$item"
    done
    shopt -u nullglob
    for item in .env .vscode HUMAN_GIT_GUIDE.md backups familiars static/familiar_avatars \
        instances/testgym "Claude outputs" _sync_tmp_dir pending_vessel_assets sites \
        scripts/.seed_promotions_state.json scripts/setup_mac_clone.sh Claude.md; do
        copy_item "$item"
    done
    # The session notes are newer here only while GitHub is still at this commit.
    if [ "$(git -C "$NEW" rev-parse --short=7 HEAD)" = "cb117c4" ]; then
        copy_item SESSION_STATE.md
    fi
}

build_python_env() {
    command -v conda >/dev/null 2>&1 || stop "files are copied, but conda was not found. Python setup is still to do."
    local base
    base="$(conda info --base)"
    [ -x "$base/envs/kotodama/bin/python" ] || conda create -y -n kotodama python=3.11
    "$base/envs/kotodama/bin/python" -m venv "$NEW/venv"
    "$NEW/venv/bin/pip" install -r "$NEW/requirements.txt" -r "$NEW/requirements-dev.txt"
}

main() {
    check_ready
    clone_repo
    copy_local_files
    build_python_env
    echo ""
    echo "DONE. Work in $NEW from now on. The old folder is untouched: $OLD"
    git -C "$NEW" status --short
}

main
