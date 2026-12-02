#!/usr/bin/env bash
# pre-commit-tests.sh — Claude Code PreToolUse hook (Bash tool).
#
# Reads the hook JSON from stdin. If the command Claude is about to run contains a
# `git commit`, runs the full test suite first and blocks the commit (exit 2, failing
# output on stderr, which Claude Code shows to Claude) when it fails or cannot run.
# Every other command passes through untouched (exit 0).
#
# Python is used to parse the JSON (no jq). The repo venv comes first because
# /usr/bin/python3 is Apple's Xcode shim, which fails until the Xcode licence is accepted.
set -u

ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)}"
VENV_PY="$ROOT/venv/bin/python"
OUTPUT_TAIL_LINES=60

pick_python() {
    local candidate
    for candidate in "$VENV_PY" /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
        if "$candidate" -c 'import json' >/dev/null 2>&1; then echo "$candidate"; return 0; fi
    done
    return 1
}

PY="$(pick_python)" || { echo "pre-commit-tests: no working Python to read the hook input" >&2; exit 2; }

# Prints "commit" when the command runs `git commit` (also `git -C dir commit`, after && or ;).
is_commit="$("$PY" -c '
import json, re, sys
command = json.load(sys.stdin).get("tool_input", {}).get("command", "") or ""
git_commit = re.compile(r"\bgit(?:\s+(?:-C|-c)\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+commit\b")
print("commit" if git_commit.search(command) else "")
' 2>/dev/null)"

[ "$is_commit" = commit ] || exit 0

if [ ! -x "$VENV_PY" ]; then
    echo "pre-commit-tests: $VENV_PY not found, so the tests cannot run. Commit blocked." >&2
    exit 2
fi

cd "$ROOT" || { echo "pre-commit-tests: cannot cd to $ROOT. Commit blocked." >&2; exit 2; }
# Parallel run (pytest-xdist, ~50 s instead of 6-8 min on mac2021). A Mac without it falls back to
# the serial run, so the hook keeps working until `pip install -r requirements-dev.txt` is run there.
PARALLEL_ARGS=()
"$VENV_PY" -c 'import xdist' >/dev/null 2>&1 && PARALLEL_ARGS=(-n auto)
test_output="$("$VENV_PY" -m pytest -q -x "${PARALLEL_ARGS[@]}" 2>&1)"
status=$?
if [ "$status" -ne 0 ]; then
    {
        echo "pre-commit-tests: pytest failed (exit $status). Commit blocked. Last lines:"
        echo "$test_output" | tail -n "$OUTPUT_TAIL_LINES"
    } >&2
    exit 2
fi
exit 0
