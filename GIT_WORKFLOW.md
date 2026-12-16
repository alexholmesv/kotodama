# Kotodama — Git Workflow & AI Coordination Protocol

> **Audience:** Any AI agent (Claude, DeepSeek, Gemini, etc.) or human developer
> working on Kotodama. This document is the single source of truth for how code
> moves from local edits to production. Follow it exactly. No exceptions.
>
> **Human developer?** Also read `HUMAN_GIT_GUIDE.md` — it covers the same
> workflow in plain language with exact copy-paste commands.

---

## Rule 0 — Who commits and pushes (read this before ANY git step)

**Amended 2026-12-02 (Alex): Claude Code may commit; nobody else does, and every push is Alex's.**

**A. Claude Code sessions in this repo** (they load `.claude/settings.json` and its hooks):
- May run `git commit` itself, on `staging` only, once a task is finished and verified,
  unless Alex says not to for that task ("do not commit" in a request always wins).
- Before committing: `bash scripts/git-clean.sh`, read `git status`, then `git add <specific
  files>`. Never stage the never-stage list in `SESSION_STATE.md` (`.env`, `*.db`, `sites/`,
  `Claude outputs/`, other vessels, etc.). Vessel first, then the parent pointer.
- The `PreToolUse` hook (`.claude/hooks/pre-commit-tests.sh`) runs the full pytest suite
  before every `git commit` and blocks it if anything fails. Never bypass it (no
  `--no-verify`, no rewording the command to dodge the hook); fix the failure instead.
- **`git push` always waits for Alex**: `permissions.ask` makes Claude Code ask him each
  time. Never use another spelling of a push to avoid that prompt. Push to `staging` only.
- After committing, tell Alex what was committed (hash + message), then run the push itself
  (`git push origin staging`, vessel first). Claude Code's approval prompt is Alex's
  decision: he accepts or declines it; do not hand him push commands to paste instead
  (Alex, 2026-12-02). If he declines, leave the commit unpushed and say so.

**B. Every other AI** (Claude chat / Project / Cowork, DeepSeek, any other): unchanged.
It never runs `git commit` or `git push`; it hands Alex exact copy-pasteable commands and he
runs them in his own terminal. The only exception: Alex explicitly asks it to commit or push
("you commit", "commit it for me"), which he does only from mobile.
- "Let's commit now", "commit plan" or just "commit" is NOT an explicit ask. It means
  "give me the commands".

**Both:**
- **Every handoff block starts with `bash scripts/git-clean.sh` as its first line, every
  time, no exception.** Never a block that starts at `cd instances/<vessel>`.
- Vessel first, then parent. Both on `staging`. Never `main`.
- No Claude/Anthropic references or attribution trailers in commit messages or PR text.
- Slip on 2026-11-09: a chat AI committed five times itself and left `git-clean.sh` out of
  a push block. Do not repeat it.

Handoff block shape:

```bash
bash scripts/git-clean.sh

cd instances/<vessel>
git add <specific files>
git commit -m "type(scope): description"
git push origin staging

cd ../..
git add <specific files> instances/<vessel>
git commit -m "type(scope): description"
git push origin staging
```

---

## Working folder — one clone per Mac (2026-11-30)

- Work only in `/Users/rulo/Developer/kotodama`, on each Mac. Never keep a clone in a synced
  folder (iCloud Desktop/Documents, Dropbox). The old iCloud copy was found damaged on 2026-11-30.
- `~/Documents/Coding/kotodama` is retired: no work and no commits there. Keep it as a fallback.
- Code moves between the Macs only through git. Push before leaving a Mac.

When you sit down at a Mac:

```bash
cd /Users/rulo/Developer/kotodama
git pull --rebase --autostash
git submodule update --init
git -C instances/improvazilla checkout staging
git -C instances/improvazilla pull --rebase
```

Use the last two lines for any other vessel you are about to change. If a command stops with an
error, do not force it.

**Not synced by git** (each Mac has its own copy): `.env`, `*.db`, `familiars/`, `backups/`,
`static/familiar_avatars/`, `sites/`, `HUMAN_GIT_GUIDE.md`, local edits to `Claude.md`, `venv/`.
If `.env` changes, copy it to the other Mac by hand.

**SSH:** each Mac has its own GitHub key (`kotodama mac2021`, `kotodama mac2025`). Do not copy
private keys. On `Permission denied (publickey)`: `ssh-add -l`; if it lists no key, load this
Mac's key with `/usr/bin/ssh-add --apple-use-keychain <path to the private key>`.

**Setting up a Mac (once):** stop the local server, then run
`bash scripts/setup_mac_clone.sh` from the old folder. It clones to the new path, checks the
repositories, copies the local files and builds `venv` (needs conda and working GitHub SSH).

---

## The Core Problem This Document Solves

Changes that never reach production. Commits sitting on a branch that nobody
merges. A vessel submodule pushed to the parent before its own remote — making
Render's deploy fail silently while the old version keeps serving traffic.
Engine changes shipped to live clients without a review gate.

This document eliminates all of that.

## Pre-Push Hook — Submodule Guard

A `pre-push` git hook lives at `scripts/hooks/pre-push`. It runs automatically
before every `git push` and **blocks the push** if any submodule SHA the parent
points to doesn't yet exist on the submodule's remote.

```
[pre-push] Verifying submodule SHAs exist on their remotes...
[pre-push] OK: instances/bigyes @ 2a80a6f
[pre-push] OK: instances/dojodesk @ 1e8572b

  ╔══════════════════════════════════════════════════════════════╗
  ║  PUSH BLOCKED — submodule not pushed to its remote           ║
  ╚══════════════════════════════════════════════════════════════╝

  Submodule : instances/rayfitness
  SHA       : 4c8b6cc
  Remote    : https://github.com/alexholmesv/vessel-rayfitness.git

  Fix:
    cd instances/rayfitness
    git push origin staging
    cd ../..
    git push origin staging   ← retry after vessel is pushed
```

**The hook is self-installing.** `git-clean.sh` copies it into `.git/hooks/`
on every session start.

To install manually (after a fresh clone):
```bash
bash scripts/install-hooks.sh
```

---

## 1. Branch Strategy

**Two branches. That's it.**

| Branch | Purpose | Who touches it | Render deploys? |
|---|---|---|---|
| `staging` | All development — AI work, refactors, experiments | AI + human | **No** |
| `main` | Production baseline | Merge from staging only | **Yes — every push goes live** |

### Rules

- **All work happens on `staging`.** Every commit, refactor, and experiment
  lands on `staging` first.
- **`main` is never committed to directly.** It is only updated by a
  `git merge --no-ff staging` after explicit review and a passing test suite.
- **No feature branches.** Solo project. Feature branches create ghost commits
  that never get merged.
- **`staging` is always ahead of or equal to `main`.** If `main` is ahead of
  `staging`, something went wrong — investigate before continuing.

### What this means for vessel submodules

**Corrected 2026-07-16 — the paragraph below was wrong. Vessels also live on
`staging`, never `main`. `main` is production for a vessel exactly as it is
for the parent — pushing a vessel's `main` goes live for that vessel. Do not
push a vessel to `main` for routine development work.**

Vessels (`instances/bigyes`, etc.) commit and push to their own `staging`
branch. The kotodama parent advances its submodule pointer on `staging`
during development. Production for a vessel is only touched during an
explicit, reviewed release — same discipline as the parent repo.

This means vessel changes are automatically gated behind the staging→main
review. No special vessel branching needed.

---

## 2. Clearing Stale Lock Files

Git lock files (`index.lock`, `HEAD.lock`, `maintenance.lock`) are left behind
when a git process crashes or is interrupted — or when macOS Spotlight
(`mds_stores`) indexes inside `.git/` and holds file handles.
Run this script to clear them before starting any session:

```bash
bash scripts/git-clean.sh
```

The script:
1. Stamps `.metadata_never_index` in every `.git` dir — stops Spotlight permanently
2. Kills any process holding open handles inside `.git/` via `lsof`
3. Disables `maintenance.auto` and `gc.auto` globally and per-repo
4. Removes every `*.lock` file with a retry loop
5. Prints `git status` so you know the repo is clean

### If locks persist after the script

```bash
# Find what process is holding the lock
lsof | grep "kotodama/.git"

# Kill it (replace 12345 with actual PID)
kill -9 12345

# Delete locks manually
find /Users/rulo/Developer/kotodama/.git -name "*.lock" -delete
```

If `rm` is denied, prefix with `sudo`.

---

## 3. Daily Development — Commit and Push to Staging

Every session that touches code follows this loop.

### Phase 1 — Confirm clean state

```bash
bash scripts/git-clean.sh
git fetch origin
git checkout staging          # must always be on staging
git status                    # must show: nothing to commit, working tree clean
git log --oneline -5
```

If `git status` shows uncommitted changes you didn't make: **stop.** Do not
commit or push until the source is known.

### Phase 2 — Commit

```bash
git add -A
git status          # READ THIS. Confirm every staged file is intentional.
git commit -m "type(scope): description"
```

Commit message format: `type(scope): description`
- `fix(bigyes): correct weekly calendar timezone offset`
- `feat(admin): add reprovision checkbox to conjure dialog`
- `refactor(engine): decompose routes.py into routes/ package`

**Never use `git add .` without reading `git status` first.** You will commit
`.env`, `.db` files, or venv directories.

### Phase 3 — Push to staging

#### Parent repo only (no vessel changes):

```bash
git push origin staging
```

#### Vessel changes (submodule push order is non-negotiable):

```bash
# Step A — push the vessel FIRST
cd instances/<vessel>
git add -A
git commit -m "fix(vessel): description"
git push origin staging       # vessels always push to their own staging branch — never main, main is production

# Step B — advance the parent pointer on staging
cd ../..
git add instances/<vessel>
git commit -m "vessel(<vessel>): advance submodule pointer"
git push origin staging       # parent pointer advances on staging
```

**Never push the parent pointer before the vessel is pushed.**
**Never push a vessel to `main` for routine work — vessel `main` is production, exactly like the parent repo's `main`. Vessels stay on `staging` until an explicit release.**

#### Multiple vessels changed:

```bash
# Push ALL vessels first
cd instances/bigyes && git push origin staging && cd ../..
cd instances/dojodesk && git push origin staging && cd ../..

# Then advance all pointers in one parent commit
git add instances/bigyes instances/dojodesk
git commit -m "vessel(bigyes, dojodesk): advance submodule pointers"
git push origin staging
```

---

## 4. Releasing to Production — staging → main

This is the only time `main` is touched. Do not rush this section.

### Prerequisites (all must be true before merging)

```bash
# 1. Tests pass on staging
python -m pytest tests/ -q
# Must show: N passed, 0 failed (pre-existing failures documented)

# 2. staging is clean — no uncommitted work
git status   # must be clean

# 3. You are on staging
git branch   # staging should have * next to it
```

### The merge

```bash
# Switch to main
git checkout main

# Pull latest main (in case any hotfix was applied directly — rare, emergency-only)
git pull origin main

# Preview what you are about to merge
git log main..staging --oneline
# Read this list. Every line is a commit that will go live.

# Merge with a merge commit (preserves history, shows when each release landed)
git merge --no-ff staging -m "release: merge staging → main — <brief description>"

# Push main → triggers Render deploy
git push origin main
```

### Verify production

```bash
# Check the health endpoint — must match local HEAD
curl -s https://kotodamaapp.com/health
git rev-parse HEAD
# Both git_sha values must match exactly.
```

If SHAs don't match within 5 minutes → Render dashboard → Manual Deploy → Deploy latest commit.

### After the merge — sync staging back up

```bash
# Keep staging in sync with main after the merge commit
git checkout staging
git merge main
git push origin staging
```

---

## 5. AI Agent Protocol — Parallel Work Rules

Multiple AIs can work simultaneously. These rules prevent overlap.

### Before starting any work

```bash
git fetch origin
git checkout staging
git status                       # must be clean
git log --oneline -5
```

If `git status` shows uncommitted changes that you didn't make: **stop.**

### Sync check before pushing

```bash
git fetch origin
git diff origin/staging..HEAD --name-only    # your unpushed changes
git diff HEAD..origin/staging --name-only    # changes pushed by others while you worked
```

If `origin/staging` is ahead of your local branch:
```bash
git pull --rebase origin staging
# Resolve any conflicts, then push
```

Never use `git pull` (merge). Always `git pull --rebase origin staging`.

---

## 6. End-of-Session Checklist

Every AI session **must** confirm all of these before closing:

```
[ ] git status shows: nothing to commit, working tree clean
[ ] git log --oneline -3 shows my commits at the top of staging
[ ] git push origin staging completed with no errors
[ ] For vessel changes: vessel was pushed before parent pointer
[ ] SESSION_STATE.md updated with current microstep and next step
[ ] If this was a production release: health SHA matches HEAD
```

---

## 7. Commit Message Reference

| Type | When to use |
|------|-------------|
| `feat` | New feature or UI element |
| `fix` | Bug fix |
| `chore` | Config, tooling, dependency updates |
| `docs` | Documentation only |
| `refactor` | Code restructure, no behaviour change |
| `vessel` | Advancing a submodule pointer in the parent |
| `db` | Schema migration or database change |
| `release` | The staging→main merge commit only |

Scope is the affected area: `admin`, `bigyes`, `dojodesk`, `rayfitness`,
`engine`, `auth`, `health`, etc.

---

## 8. What Never to Do

| Don't | Because |
|-------|---------|
| Commit or push directly to `main` | Bypasses the review gate; goes live immediately |
| `git add .` without reading `git status` | Commits `.env`, `.db`, venv files |
| Push parent before vessel | Breaks the Render deploy |
| `git pull` (merge) | Creates merge commits that pollute history |
| Create a feature branch | Creates an unmerged branch that rots |
| Rebase or amend pushed commits | Rewrites shared history, causes divergence |
| `git stash` across sessions | Stashes are invisible to other AIs and get lost |
| Assume production updated automatically | Always verify with the health endpoint |
| Merge staging→main without running tests | Client code goes live untested |

---

## 9. Quick Reference Card

```
SESSION START (always):
  bash scripts/git-clean.sh
  git fetch origin
  git checkout staging
  git status             ← must be clean

DAILY DEV WORK (commit to staging):
  git add -A
  git status             ← read it
  git commit -m "type(scope): description"
  git push origin staging

VESSEL CHANGES (submodule push order):
  cd instances/<vessel>
  git push origin staging   ← never main, main is production for vessels too
  cd ../..
  git add instances/<vessel>
  git commit -m "vessel(<vessel>): advance pointer"
  git push origin staging

RELEASE (staging → main → production):
  python -m pytest tests/ -q          ← tests must pass
  git checkout main
  git pull origin main
  git log main..staging --oneline     ← read what's going live
  git merge --no-ff staging -m "release: ..."
  git push origin main
  curl -s https://kotodamaapp.com/health   ← verify SHA
  git checkout staging && git merge main && git push origin staging
```
