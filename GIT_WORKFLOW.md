# Kotodama — Git Workflow & AI Coordination Protocol

> **Audience:** Any AI agent (Claude, DeepSeek, Gemini, etc.) or human developer
> working on Kotodama. This document is the single source of truth for how code
> moves from local edits to production. Follow it exactly. No exceptions.

---

## The Core Problem This Document Solves

Changes that never reach production. Commits sitting locally or on a branch that
nobody merges. Two AIs writing to the same files simultaneously. A human spending
hours debugging a "bug" that was already fixed but never deployed. A vessel
submodule pushed to the parent before its own remote — making Render's deploy
fail silently while the old version keeps serving traffic.

This document eliminates all of that.

## Pre-Push Hook — Submodule Guard

A `pre-push` git hook lives at `scripts/hooks/pre-push`. It runs automatically
before every `git push` on the parent repo and **blocks the push** if any
submodule SHA the parent points to doesn't yet exist on the submodule's remote.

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
    git push origin main
    cd ../..
    git push origin main   ← retry after vessel is pushed
```

**The hook is self-installing.** `git-clean.sh` copies it into `.git/hooks/`
on every session start, so no AI or human needs to remember to install it.

To install manually (after a fresh clone):
```bash
bash scripts/install-hooks.sh
```

---

## 1. Branch Strategy — Simple and Strict

**There is one branch: `main`.**

- All AIs and humans work directly on `main`.
- No feature branches. No `fix/` prefixes. No `ai-claude-session-xyz` branches.
- If you created a branch, merge it to `main` and delete it immediately.
- `main` is always deployable. Every push to `main` triggers a Render auto-deploy.

**Why no feature branches?** Because Kotodama has a single developer and multiple
AI agents. Feature branches create exactly the "ghost commit" problem this doc
exists to prevent — a branch that nobody remembers to merge.

---

## 2. Clearing Stale Lock Files

Git lock files (`index.lock`, `HEAD.lock`, `maintenance.lock`) are left behind
when a git process crashes or is interrupted — or when macOS Spotlight
(`mds_stores`) indexes inside `.git/` and holds file handles that block writes.
Run this script to clear them before starting any session:

```bash
bash scripts/git-clean.sh
```

The script does five things in order:
1. Stamps `.metadata_never_index` in every `.git` dir — permanently stops
   Spotlight from opening git object files (the root cause of persistent locks)
2. Kills any process (`mds_stores`, `git maintenance`, `git gc`) holding open
   handles inside `.git/` via `lsof`
3. Disables `maintenance.auto` and `gc.auto` globally and per-repo
4. Removes every `*.lock` file with a retry loop
5. Prints `git status` so you know the repo is clean

Safe to run at any time — never touches code, commits, or history.

### If locks persist after the script

```bash
# Find what process is holding the lock
lsof | grep "kotodama/.git"

# Kill it by PID (replace 12345 with the actual PID)
kill -9 12345

# Then delete locks manually
find /Users/rulo/Documents/Coding/kotodama/.git -name "*.lock" -delete
```

If `rm` is denied, prefix with `sudo`.

### Root cause: macOS Spotlight

The confirmed cause of persistent `index.lock` collisions in this repo is
`mds_stores` (Spotlight metadata indexer, PID visible as `com.apple` in `lsof`).
It opens thousands of read handles on git object files and holds them
indefinitely, blocking any git write operation.

The `.metadata_never_index` stamp file tells Spotlight to skip that directory
entirely. `git-clean.sh` creates this file automatically on every run. Once
stamped, the problem does not recur.

---

## 3. The Mandatory Commit → Push → Verify Loop

Every session that touches code **must** complete all three phases. Stopping after
commit is the root cause of the deployment gap problem.

### Phase 1 — Commit

```bash
# From the repo root (kotodama/)
git add -A
git status          # READ THIS. Confirm every changed file is staged.
git commit -m "type(scope): concise description"
```

Commit message format: `type(scope): description`
- `fix(dojodesk): correct schedule overlap query`
- `feat(admin): add reprovision checkbox to conjure dialog`
- `chore: update architecture.md`

**AI rule:** Never commit with `git add .` without first running `git status`.
Verify staged files match the actual changes made in this session.

### Phase 2 — Push (Order is Non-Negotiable for Vessel Work)

#### If changes are only in the parent repo (kotodama/):

```bash
git push origin main
```

#### If changes touch a vessel (instances/<vessel>/):

```bash
# Step A — push the vessel submodule FIRST
cd instances/<vessel>
git add -A
git commit -m "fix(vessel): description"
git push origin main

# Step B — update and push the parent pointer
cd ../..
git add instances/<vessel>
git commit -m "vessel(<vessel>): advance submodule pointer"
git push origin main
```

**Never push the parent before the vessel.** Render will try to check out a
submodule SHA that doesn't exist on the vessel's remote and the deploy will fail.

#### If changes touch multiple vessels:

```bash
# Push ALL vessels first
cd instances/bigyes && git push origin main && cd ../..
cd instances/dojodesk && git push origin main && cd ../..

# Then advance all parent pointers in one commit
git add instances/bigyes instances/dojodesk
git commit -m "vessel(bigyes, dojodesk): advance submodule pointers"
git push origin main
```

### Phase 3 — Verify Production

**This step is mandatory.** Do not close the session without confirming deployment.

```bash
# 1. Confirm local push succeeded
git log --oneline -3
git status   # should show: nothing to commit, working tree clean

# 2. Check the health endpoint (returns full SHA)
curl -s https://kotodamaapp.com/health
# Expected: {"git_sha": "<full 40-char sha>", "ok": true}

# 3. Compare against your local HEAD
git rev-parse HEAD
# Both must match exactly. If not, a deploy failure occurred.
```

If the SHAs don't match within 5 minutes of pushing → Render dashboard → Manual Deploy → Deploy latest commit.

If the SHAs don't match → go to Render dashboard → Manual Deploy → Deploy latest commit.

---

## 4. AI Agent Protocol — Parallel Work Rules

Multiple AIs can work simultaneously on different tickets. These rules prevent
overlap and merge conflicts.

### Before Starting Any Work

An AI **must** run these three commands before touching any file:

```bash
git fetch origin
git status
git log --oneline -5
```

- `git fetch origin` — pulls remote state without merging. Tells you if another
  AI pushed while you were working.
- `git status` — confirms you're on `main` with a clean working tree.
- `git log --oneline -5` — shows the last 5 commits so you know what's already done.

If `git status` shows uncommitted changes that you didn't make: **stop**. Tell the
human. Do not commit or push until the source of those changes is known.

### Claiming a Ticket

Since AIs can't lock files, the coordination rule is: **one AI per file set at a time**.

Before starting, state in your session which files you will modify. Example:
> "I will be modifying: `vessel_engine/routes.py`, `vessel_engine/db_helpers.py`,
> `instances/dojodesk/templates/schedule.html`"

If another AI is already modifying those files in an open session, wait or work
on a different ticket.

### Before Finishing — Sync Check

Before committing, always run:

```bash
git fetch origin
git status
git diff origin/main..HEAD --name-only
```

If `origin/main` is ahead of your local branch (another AI pushed while you worked):

```bash
git pull --rebase origin main
# Resolve any conflicts manually
# Then continue with Phase 2 (push)
```

Never use `git pull` (merge). Always `git pull --rebase origin main` to keep
history linear.

### The "Other AI Finished First" Scenario

AI-A finishes ticket 1 and pushes. AI-B is still working on ticket 2 and doesn't
know ticket 1 was merged.

AI-B's mandatory pre-push check:
```bash
git fetch origin
git log origin/main..HEAD --oneline   # shows YOUR unpushed commits
git log HEAD..origin/main --oneline   # shows THEIR commits you don't have
```

If the second command shows commits: `git pull --rebase origin main` before pushing.

This is why `git fetch origin` at session start and before every push is non-negotiable.

---

## 5. Human Manual Deployment — Step-by-Step

Use this when an AI confirms code is pushed but production hasn't updated.

### Check Current Production SHA

1. Visit `https://kotodamaapp.com/health` in your browser
2. Look for `"git_sha"` in the JSON response
3. Compare against GitHub: `https://github.com/alexholmesv/kotodama/commits/main`
   — the top commit SHA should match

### Trigger a Manual Deploy on Render

1. Go to [dashboard.render.com](https://dashboard.render.com)
2. Click on the **kotodama** service
3. Click **Manual Deploy** (top right) → **Deploy latest commit**
4. Watch the **Logs** tab — a successful deploy ends with:
   ```
   [INFO] Booting worker with pid: ...
   [INFO] Worker booting (pid: ...)
   ```
5. Refresh `https://kotodamaapp.com/health` — the `git_sha` should now match

### If the Deploy Fails

Look for the error in the Render Logs tab. Common causes:

| Error | Fix |
|-------|-----|
| `Submodule ... not found` | A vessel was committed in the parent before being pushed. Push the vessel repo first, then re-trigger deploy. |
| `ModuleNotFoundError` | A new Python dependency wasn't added to `requirements.txt`. Add it, commit, push. |
| `db_init error` | Check `/var/data/` permissions in the Render Shell tab. |
| Build timeout | Render free tier has a 15-minute build limit. Optimize if needed. |

### Check Submodule State

If you suspect a submodule pointer problem:

```bash
# Local check
git submodule status

# Output format:
# +abc1234 instances/bigyes (heads/main)   ← + means pointer is ahead of local commit
#  abc1234 instances/bigyes (heads/main)   ← clean
# -abc1234 instances/bigyes (heads/main)   ← - means not initialized
```

If any line shows `+` or `-`, something is out of sync. Fix:

```bash
# Reinitialize (for -)
git submodule update --init --recursive

# For + (parent pointer ahead of vessel remote)
cd instances/<vessel>
git push origin main
cd ../..
git add instances/<vessel>
git commit -m "vessel(<vessel>): sync submodule pointer"
git push origin main
```

---

## 6. The End-of-Session Checklist

Every AI session **must** confirm all of these before closing:

```
[ ] git status shows: nothing to commit, working tree clean
[ ] git log --oneline -3 shows my commits at the top
[ ] git push origin main completed with no errors
[ ] For vessel changes: vessel was pushed before parent pointer
[ ] Production health SHA matches local HEAD SHA
    OR a Render manual deploy was triggered and confirmed
[ ] architecture.md updated if routes, schema, or modules changed
[ ] CHANGELOG.md entry added for this session's changes
```

If any box is unchecked, the session is not done.

---

## 7. Commit Message Reference

| Type | When to use |
|------|-------------|
| `feat` | New feature or UI element |
| `fix` | Bug fix |
| `chore` | Config, tooling, dependency updates |
| `docs` | Documentation only |
| `refactor` | Code restructure, no behavior change |
| `vessel` | Advancing a submodule pointer in the parent |
| `db` | Schema migration or database change |

Scope is the affected area: `admin`, `bigyes`, `dojodesk`, `rayfitness`,
`engine`, `auth`, `health`, etc.

Examples:
```
feat(admin): add force_clean reprovision checkbox to conjure dialog
fix(dojodesk): prevent double-booking on recurring class schedules
vessel(bigyes, rayfitness): advance submodule pointers after fee fix
db(engine): add expires_at column to challenge_entries
chore: pin py7zr==1.0.0 in requirements.txt
```

---

## 8. What Never to Do

| Don't | Because |
|-------|---------|
| `git add .` without reading `git status` | You'll commit unintended files (venv, .env, .db) |
| `git commit` without `git push` at session end | Creates exactly the ghost-commit problem |
| Push parent before vessel | Breaks the Render deploy |
| `git pull` (merge) | Creates merge commits that pollute history |
| Create a feature branch | Creates an unmerged branch that rots |
| Rebase or amend pushed commits | Rewrites shared history, causes divergence |
| Assume production updated automatically | Always verify with the health endpoint |
| `git stash` across sessions | Stashes are invisible to other AIs and get lost |

---

## 9. Quick Reference Card

```
SESSION START:
  bash scripts/git-clean.sh   ← always first; removes stale lock files
  git fetch origin
  git status                  ← must be clean
  git log --oneline -5

DURING WORK:
  git add -A
  git status          ← read it
  git commit -m "type(scope): description"

PUSH (vessels first if applicable):
  cd instances/<vessel> && git push origin main && cd ../..
  git add instances/<vessel>
  git commit -m "vessel(<vessel>): advance pointer"
  git push origin main

VERIFY:
  curl -s https://kotodamaapp.com/health   ← git_sha must match HEAD
  git rev-parse HEAD
```
