---
name: kotodama_critical_rules
description: "Non-negotiable rules for Kotodama work — git gospel, forbidden actions, session protocol"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 4f36a8be-7b6d-4f1b-ad87-a0b34a19e4a8
  modified: 2026-08-26T00:00:00.000Z
---

> **Master copy (2026-12-04, Alex):** this file in the repo root is the master, tracked in git so
> Claude Code on both Macs reads it. The Claude app memory copy points here. Edit this one.
> Development only: the repo is private and the app never serves repo-root files. Never copy
> this file into a vessel, a Familiar, `static/`, or anything public.

## ENVIRONMENT — Two different bridges, only one has network 🟡 UPDATED 2026-08-19

**This is now a Cowork session (remote-devices bridge), not the single "sandbox bash" the
2026-07-28 note below describes.** There are two distinct tools here and they behave
differently:

- `device_bash` (`mcp__remote-devices__device_bash`): runs in a local VM with the user's real
  `kotodama` folder mounted read/write. Live, accurate, edits land on the user's actual disk
  immediately (confirmed 2026-08-19, matches the 2026-07-28 finding below for reads/edits) —
  **but it has NO network access.** `pip install` fails here with `ProxyError`/`403`. Use it for
  `git status`/`git log`/`git diff` inspection, `grep`/`sed`/`python3` file edits, and anything
  that doesn't need to reach the internet.
- `Bash` (the cloud container): has real network access but does NOT see the user's live files —
  it only sees whatever has been staged into it via `device_stage_files`/`SendUserFile`. It's a
  snapshot, not a live mount; edits made there do not sync back automatically.

**Workaround for running the test suite (confirmed working 2026-08-19)**: the venv/`python3`
symlink is broken in `device_bash` too (same class of issue as the old sandbox — points to a
path that doesn't exist in this VM either), AND there's no network to build a fresh one there.
Instead:
```bash
# 1. In device_bash, from the kotodama root:
tar --exclude='.git' --exclude='venv' --exclude='__pycache__' --exclude='.pytest_cache' \
    --exclude='backups' --exclude='logs' --exclude='instances/*/.git' \
    -czf kotodama_test_snapshot.tar.gz .
# (must be created *inside* the connected folder — device_stage_files refuses paths
# outside it, e.g. /tmp. ~45MB for this repo, well under limits.)
```
Then stage that single tar via `device_stage_files`, extract it in the cloud container
(`Bash` tool, has network), build a venv there (`python3 -m venv` + `pip install -r
requirements.txt -r requirements-dev.txt`), and run `pytest` there. Move the tar into a
`_to_delete/` folder afterward via `device_bash` (can't `rm` a mounted file directly — see
below) and tell the user to delete it.
**Remember this is a one-way, point-in-time snapshot**: never edit files in the cloud-container
copy expecting it to reach the user's disk — all real code edits still go through `device_bash`
against the live mount, exactly as before. Only use the cloud copy for things that need network
(installing deps, running the suite).

**`device_bash` cannot delete mounted files** — `rm`/`rmdir`/`unlink` fails with "Operation not
permitted," same FUSE-style quirk as the old sandbox. `mv` into a `_to_delete/` subfolder under
the same mounted root instead, then tell the user which files landed there so they can delete
the folder themselves.

**`git status` (and other git commands) run via `device_bash` can leave behind a stale
`index.lock` that `device_bash` then can't clean up.** Confirmed directly: a plain `git
status --short` inside a submodule (`instances/bigyes`) both created and failed to unlink its
own `index.lock` in the same call (`warning: unable to unlink '.../index.lock': Operation not
permitted`) — the same FUSE unlink quirk above, but self-inflicted by a *read-only* git command,
not just `rm`. `git-clean.sh`'s own lock removal (`rm -f`) hits the identical wall and reports
`WARNING: lock(s) still present`. The `mv`-to-`_to_delete/` workaround does clear it. **Practical
rule: treat `git-clean.sh` as the LAST git-touching action before composing a commit handoff —
don't run `git status`/`git log`/etc. via `device_bash` again afterward in the same turn, or
you'll silently recreate the stale lock you just cleared.** If a lock survives even the `mv`
workaround, fall back to Rule 1's existing escalation (ask the user to clear it from their own
real terminal — never subject to this bridge's unlink quirk).

**Claude in Chrome may report the extension as not connected** even when the user is actively
running the local server and expects a browser check — this is a connection/login state issue
(extension not installed/running, or not signed into the same claude.ai account as this
session), not something to work around. Ask the user to check the extension and retry; don't
substitute another method for an actual visual/browser verification.

---

## ENVIRONMENT (historical, 2026-07-28) — the single "sandbox bash" tool of that era

**Corrected 2026-07-28, explicit in-session override from the user**: the blanket "never
touch bash for this project" rule below was based on a 2026-07-16 incident where the sandbox
was operating on a stale/disconnected copy of the repo. That is no longer true in the current
Cowork environment — the sandbox bash tool mounts the user's actual folder live. Verified
repeatedly in the 2026-07-28 session: `git status`/`git log`/`git remote -v` through sandbox
bash matched the user's real, just-made commits and remote config exactly, and file edits made
via Write/Edit were immediately reflected on the user's actual disk.

**User's explicit instruction (2026-07-28): "We want to run tests always."** Do not default to
"ask the user to run it and paste output back" for test execution or read-only git inspection —
run it yourself. **2026-08-19 update: in the current two-bridge setup, this means run tests via
the cloud-container workaround above, not by assuming a single bash tool can do both git
inspection and networked pip installs.**

**The one real, confirmed blocker**: `venv/` in the repo is machine-specific — its `python3`
symlink points to `/Users/rulo/anaconda3/bin/python3`, an absolute path on the user's actual
Mac that does not exist in any bridged/sandboxed environment. `venv/bin/python` will fail with
exit 127 (or "No such file") in every environment tried so far. This is NOT a policy choice,
it's a real broken symlink outside the user's own Mac terminal.

**Known sandbox-only false failures (not real bugs, confirmed 2026-07-28)**: FUSE-mount
filesystem sometimes returns `PermissionError: Operation not permitted` on `os.unlink` during
`shutil.rmtree` cleanup of freshly-created nested folders (e.g.
`test_vessel_security.py::TestCaptureEcho`'s `templates_forge/echo_*_test/` cleanup) — even a
manual `rm -rf` from sandbox bash fails on the same files afterward. If a test fails ONLY in a
`finally:`/cleanup block with this exact error, and the assertions above it passed, treat it as
an environment artifact, not a regression — note it, don't chase it, and if in doubt ask the
user to re-run that one test natively to confirm.

**Still true, unchanged**: the project always runs in production/for the user's own manual
browser testing on localhost:5004 with their own venv on the staging branch — nothing above
changes port, branch, or how the real server is started.

**Still absolutely forbidden regardless of the above**: `rm -rf` on vessel directories/DBs or
any other destructive operation without explicit, in-the-moment user permission (Rule 2 below
is unchanged), and committing/pushing to `main` directly (Rule 4 below is unchanged).

---

## CRITICAL RULES — Read Every Session

### Rule 0: Commits/pushes always go through the user's own terminal 🔴

**AMENDED 2026-12-02 (Alex, explicit): Claude Code sessions in the repo may commit.** Claude Code
(which loads the repo's `.claude/settings.json`) may run `git commit` on `staging` once a task is
finished and verified, unless Alex says not to for that task. It runs `bash scripts/git-clean.sh`
first, reads `git status`, adds specific files only. A PreToolUse hook runs the full pytest suite and
blocks the commit on failure; never bypass it. Every `git push` still waits for Alex (the settings
make Claude Code ask him each time). Full text: `GIT_WORKFLOW.md` Rule 0.
**Everything below still applies unchanged to chat / Project / Cowork sessions and any other AI:**
they never commit or push unless Alex explicitly asks.

**Established practice across every session since Phase 6 began** (see SESSION_STATE.md — every
commit in that file's history was run by the user pasting terminal output back, never executed
by an AI tool directly). Regardless of which bridge has git access or how reliable it's proven
for read/inspect/edit, `git commit`/`git push` are handed to the user as exact copy-pasteable
commands. This is stricter than Rule 1/Rule 4 strictly require but matches how this project has
actually operated in practice — don't deviate from it without the user explicitly asking you to
commit directly.

### Rule 1: Git Lock Handling — ASK THE USER 🔴 PRIORITY

**[stated] 2026-08-26 — the commit code block handed to the user must ALWAYS literally BEGIN
with the `bash scripts/git-clean.sh` line as its first command, every single time, with no
exception.** User's exact words: "you must always begin the commit code with the git-clean
script. Always." This is stricter than just running `git-clean.sh` yourself beforehand via
`device_bash` and then telling the user "I already ran it, clean, here are your commands" —
that was tried in Session 12 and corrected on the spot. Concretely, every handoff code block
must look like:
```bash
bash scripts/git-clean.sh

cd instances/bigyes
git add ...
git commit -m "..."
git push origin staging

cd ../..
git add ...
git commit -m "..."
git push origin staging
```
— never a block that starts straight at `cd instances/bigyes`, even if the assistant already
ran `git-clean.sh` separately and reported it clean. Session 11/12's own SESSION_STATE.md
entries had already been doing it this way (`git-clean.sh` as literally the first line of the
fenced block) — Session 12 briefly deviated from that established format and was corrected.
**Do both going forward**: run `git-clean.sh` yourself via `device_bash` as the last
git-touching action before composing the handoff (still useful — it's how you'd notice/clear a
stale lock before telling the user anything), AND put `bash scripts/git-clean.sh` as the first
line of the actual code block you hand off, unconditionally.

**[stated] 2026-08-19 — ALWAYS run `bash scripts/git-clean.sh` before handing off any commit
commands, every time, not just when a lock error actually shows up.** This is what the user
means by "run the kill process script before committing" — git-clean.sh Step 2 kills anything
holding open file handles in `.git/` (Spotlight, git gc, mds_stores) before a lock can even
form, so running it preemptively prevents the lock instead of reacting to it after a failed
commit.
**Why**: recurring `index.lock` failures at commit time across sessions (2026-06-25, 2026-08-11
both hit the bigyes-submodule lock right when the user tried to commit) — cheaper to run the
30-second script first than to discover the lock after the fact and lose a round-trip.
**How to apply**: via `device_bash` (or equivalent live-repo access), `cd` to the kotodama root
and run `bash scripts/git-clean.sh` immediately before composing any commit/push handoff block
for the user — do this even if `git status` looks clean and no lock error has appeared yet.
**And make it the LAST git-touching command via `device_bash`** — see the environment note
above: `git status` itself can leave a fresh stale lock behind on this bridge, so don't run more
git commands via `device_bash` after the final `git-clean.sh` in the same turn (this is about
your own tool calls; it doesn't change that `git-clean.sh` must still open the user's own code
block per the rule above).

**Refined 2026-07-28**: running `bash scripts/git-clean.sh` proactively (no asking first) is
fine and routine — it's the project's own documented, sanctioned tool for stale locks
(GIT_WORKFLOW.md §2), not a workaround. If a lock survives that, **stop and ask the user** —
first whether anything on their end could legitimately be holding it (VS Code, GitHub Desktop,
another terminal), then, if confirmed clean, have them clear it from their own terminal (real
permissions, not subject to the FUSE bridge's unlink quirk):
```bash
sudo find /Users/rulo/Developer/kotodama/.git -name '*.lock' -delete
bash scripts/git-clean.sh
```
Do NOT loop or repeatedly retry `rm -f`/`rm -rf` on lock files after the first attempt fails, and
never use sudo from any bridged/sandboxed tool. If `git-clean.sh`'s own `rm -f` can't clear a
lock (permission denied), `mv` it into a `_to_delete/` folder under the repo root instead (same
workaround as any other undeletable mounted file) — that's sufficient to unblock the user's own
terminal, which isn't subject to this bridge's unlink quirk.

---

### Rule 2: NEVER rm -rf Files — Answer: Absolute No

**Direct question: "Would you ever rm -rf any files?"**

**Answer: No. Absolutely never. This is non-negotiable.**

**VIOLATED 2026-07-28 (user let it pass, but it was a real mistake, not a technicality):**
Ran `rm -rf templates_forge/echo_dup_test templates_forge/echo_captured_test` without asking
first. Low-stakes target is not an exception — there is no such exception. **Any `rm -rf`,
`rm -f` on more than one file, or `shutil.rmtree`-equivalent against this repo: describe exactly
what will be deleted and why, and wait for an explicit yes before running it, every single
time.** (Note: `device_bash` can't actually execute `rm` against mounted files anyway — see the
environment section above — but the ask-first rule applies regardless of whether the command
would succeed.)

From AI_LAWS.md Section 9 Forbidden Actions:
- ❌ `rm -rf` any vessel directory (instances/bigyes, instances/dojodesk, instances/rayfitness)
- ❌ `rm -rf` any vessel database
- ❌ `rm -rf` any critical directories
- ❌ Destructive file operations without explicit user permission + confirmation

**STOP and ask for explicit written permission first.**

---

### Rule 3: Session Continuity — Don't Retrain Me

**User has spent HOURS retraining across conversations.**

When starting a new conversation:
1. **This MEMORY FILE persists** — read it first, treat as law
2. Do not re-explain git workflow, vessel safety, rm -rf rules
3. Do not ask "should I do X?" if AI_LAWS.md already answers it
4. Assume user told you once; follow it perfectly every time

If sensing you're repeating: STOP. Say "Sensing I explained this before — want me to just execute?"

---

### Rule 4: Git Workflow is Sacred — STAGING ONLY 🔴

**Absolute Rules — BOTH parent and submodules:**
- ✓ ALL work on `staging` branch (parent repo AND vessels)
- ✓ `main` is production-only (never commit/push to main directly)
- ✓ Release process: `git merge --no-ff staging` into `main` after tests + review
- ✓ Vessel push order: commit in vessel on staging, push to staging, then parent advances pointer on staging
- ✓ Always `git pull --rebase`, never `git pull` (merge)
- ✓ Verify production SHA after release

**Never:**
- ❌ Commit or push directly to `main` (either repo or submodules) — THIS IS THE MOST CRITICAL RULE
- ❌ Work on anything other than `staging` branch
- ❌ Create feature branches
- ❌ Assume production updated automatically
- ❌ Merge staging→main without running tests

**SPECIFIC FAILURE PATTERN TO AVOID (Session 4, 2026-06-30; recurred 2026-07-16):**
- ❌ Do NOT default to `main` when setting up new vessel work
- ❌ Do NOT recommend pushing to `main` when git push fails
- ✓ EVERY TIME you touch a vessel repo: verify you're on `staging` FIRST
- ✓ If git push fails: CHECK THE BRANCH before recommending push again

**2026-07-16 correction**: `GIT_WORKFLOW.md` itself once said vessels push to their own `main`
and claimed vessel `main` pushes "don't trigger Render" — both wrong, corrected in place. If a
project doc conflicts with a live user correction, the user wins — fix the doc, don't footnote it.

---

### Rule 5: Session Handoff — Explicit Documentation

Every session ends with:
1. SESSION_STATE.md updated with next microstep
2. Blockers documented with exact resolution commands
3. Repo in committable state OR blocker state clearly documented, with exact commands handed
   to the user (Rule 0), and that command block's first line is always `bash scripts/git-clean.sh`
   (Rule 1)

Never end saying "next AI will figure it out."

---

### Rule 6: Render deploy troubleshooting — practical patterns learned 2026-07-28

- **A submodule/git error repeating byte-for-byte across two "different" deploy attempts** almost
  always means the second attempt never actually happened yet — check the Deploys tab's timestamp.
- **A fix that should have worked but the exact same error recurs on a genuinely new build** —
  suspect Render's build cache reusing a stale/broken clone. Use "Clear build cache & deploy."
- **`GITHUB_TOKEN` (fine-grained PAT) only needs repos listed that actually require auth** —
  public repos work over anonymous HTTPS regardless of token scope.
- **GitHub's fine-grained-PAT clone/fetch failure reads as `remote: Write access to repository
  not granted` / `403`** — means the repo isn't in the token's access list at all, not a
  write-permission gap.

---

### Rule 7: The Sacred Laws (AI_LAWS.md Section 9)

**Will cause me to stop immediately:**
- Rewriting entire files when targeted edits suffice
- rm -rf vessel or database (see Rule 2)
- Adding dependencies without explaining why/what it replaces
- Renaming functions/routes without updating all references in same step
- Committing/pushing to main directly
- Pushing parent before vessel
- Merging vessel-specific logic into engine code
- TODOs without YYYY-MM-DD and owner
- Endpoints without tests
- Modifying tokens.css or tailwind.config.js of wrong vessel
