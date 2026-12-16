#!/usr/bin/env bash
# session-start.sh — run when you sit down at a Mac (and again before you leave).
# Updates staging (pull --rebase --autostash), fetches every wip/* branch, and REPORTS:
#   - uncommitted changes, commits not yet pushed, commits you are behind
#   - unfinished work saved by the OTHER Mac (it is never applied automatically)
# It never commits, never pushes, never forces. On any error it stops and tells you.
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MACHINE_FILE="${KOTODAMA_MACHINE_FILE:-$HOME/.kotodama-machine}"
REPOS=(. instances/bigyes instances/improvazilla)
export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=15"

ME="$( [ -s "$MACHINE_FILE" ] && tr -d '[:space:]' < "$MACHINE_FILE" || echo unknown )"
WARN=0
warn() { echo "  ! $*"; WARN=$((WARN + 1)); }

echo "Kotodama session start — machine: $ME"
[ "$ME" = unknown ] && warn "no machine marker; run: bash scripts/install-wip-agent.sh mac2021|mac2025"

for rel in "${REPOS[@]}"; do
    echo "== $rel"
    dir="$ROOT/$rel"
    if [ ! -e "$dir/.git" ]; then
        git -C "$ROOT" submodule update --init "$rel" >/dev/null 2>&1 || { warn "$rel: cannot initialize"; continue; }
    fi
    cd "$dir" || continue
    gd="$(git rev-parse --absolute-git-dir)"
    if [ -e "$gd/index.lock" ]; then warn "stale index.lock — run: bash scripts/git-clean.sh"; continue; fi
    if [ -d "$gd/rebase-merge" ] || [ -d "$gd/rebase-apply" ] || [ -e "$gd/MERGE_HEAD" ]; then
        warn "a rebase/merge is in progress — finish or abort it by hand"; continue
    fi

    git fetch origin --prune -q 2>/dev/null || { warn "fetch failed (offline, or SSH key not loaded: ssh-add -l)"; continue; }

    branch="$(git symbolic-ref -q --short HEAD || echo DETACHED)"
    if [ "$branch" = DETACHED ] && [ "$rel" != . ] && [ -z "$(git status --porcelain)" ]; then
        git checkout -q staging 2>/dev/null && branch=staging   # documented flow for vessels
    fi
    if [ "$branch" != staging ]; then
        warn "on '$branch', not staging — not pulling"
    else
        git pull --rebase --autostash -q 2>/dev/null || warn "pull stopped (conflict?) — resolve by hand, do not force"
    fi

    read -r behind ahead < <(git rev-list --left-right --count origin/staging...HEAD 2>/dev/null || echo "0 0")
    dirty="$(git status --porcelain | grep -c . || true)"
    [ "${ahead:-0}" -gt 0 ] && warn "$ahead commit(s) NOT pushed to origin/staging"
    [ "${behind:-0}" -gt 0 ] && warn "$behind commit(s) behind origin/staging"
    [ "$dirty" -gt 0 ] && echo "  $dirty uncommitted file(s) here (the background job saves them to wip/$ME)"

    last="$(git log -1 --format=%cr refs/kotodama/wip-pushed 2>/dev/null || true)"
    [ -n "$last" ] && echo "  last WIP save to GitHub: $last" || echo "  no WIP save from this Mac yet"

    while read -r r; do
        [ -z "$r" ] && continue
        [ "$r" = "origin/wip/$ME" ] && continue
        # Only real snapshots count; a wip branch already merged into staging holds nothing new.
        case "$(git log -1 --format=%s "$r")" in wip\(*) ;; *) continue ;; esac
        git merge-base --is-ancestor "$r" origin/staging 2>/dev/null && continue
        base="$(git rev-parse -q --verify "$r^" || true)"
        [ -z "$base" ] && continue
        # Files the snapshot changed that staging still does not have (ignore what was committed since).
        n="$(comm -12 <(git diff --name-only "$base" "$r" | sort) \
                      <(git diff --name-only origin/staging "$r" -- . ':(exclude)scripts/.seed_promotions_state.json' | sort) | grep -c . || true)"
        [ "$n" -gt 0 ] && warn "${r#origin/} holds $n unfinished file(s), saved $(git log -1 --format=%cr "$r") — NOT applied. See: git diff --stat origin/staging $r"
    done < <(git for-each-ref --format='%(refname:short)' refs/remotes/origin/wip/)
done

# Python packages: after the pull, check this Mac's venv has every pinned package at its pinned
# version (requirements-dev.txt includes requirements.txt). A new dependency added on the other Mac
# shows up here the first time this Mac starts a session.
echo "== Python packages (venv)"
REQ_FILE="${KOTODAMA_REQ_FILE:-$ROOT/requirements-dev.txt}"
VENV_PY="$ROOT/venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
    warn "no venv at venv/ — see GIT_WORKFLOW.md, 'Setting up a Mac'"
else
    missing="$("$VENV_PY" - "$REQ_FILE" <<'PY'
import os, re, sys
from importlib.metadata import version, PackageNotFoundError

def pinned(path, seen=set()):
    """Yield (name, version) for every `name==version` line, following `-r other.txt`."""
    path = os.path.abspath(path)
    if path in seen or not os.path.exists(path):
        return
    seen.add(path)
    for line in open(path):
        line = line.split("#", 1)[0].strip()
        if line.startswith("-r "):
            yield from pinned(os.path.join(os.path.dirname(path), line[3:].strip()))
        elif match := re.fullmatch(r"([A-Za-z0-9_.\-]+)==([^\s;]+)", line):
            yield match.groups()

for name, wanted in pinned(sys.argv[1]):
    try:
        installed = version(name)
    except PackageNotFoundError:
        print(f"{name} (not installed, want {wanted})")
        continue
    if installed != wanted:
        print(f"{name} (have {installed}, want {wanted})")
PY
)"
    if [ -n "$missing" ]; then
        while read -r pkg; do warn "package $pkg"; done <<< "$missing"
        echo "  INSTALL NOW, from the repo root:  venv/bin/python -m pip install -r requirements-dev.txt"
    else
        echo "  all pinned packages installed"
    fi
fi

echo
if [ "$WARN" -eq 0 ]; then echo "ALL CLEAR — nothing unpushed, nothing waiting."
else echo "$WARN item(s) need your attention (above)."; fi
exit 0
