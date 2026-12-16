# CLAUDE.md — Kotodama AI Session Entry Point
# This file is intentionally thin. All laws and procedures live in dedicated documents.
# Read in the order listed below. Do not skip steps.

---

**Working folder (2026-11-30):** `~/Developer/kotodama`, one clone per Mac, synced only through git. The copy under `~/Documents/Coding/kotodama` is retired: do not work or commit there. See `GIT_WORKFLOW.md`, "Working folder".

## Step 0 — Mandatory reads at the START OF EVERY CHAT (before anything else, no exceptions)

Read these before any other file, command or answer, and say so in your first message:

1. `Claude.md` (this file)
2. `GIT_WORKFLOW.md` — especially **Rule 0** (who commits) at the top
3. `KOTODAMA_CRITICAL_RULES.md` (repo root; master copy since 2026-12-04, development only, never copy it anywhere public)
4. `ai_memory/` (moved from the Claude app memory, 2026-12-04): read `feedback_vessel_safety.md`, `feedback_ask_clarifying_questions.md` and `kotodama_theming_philosophy.md`; the phase notes are history, index in `ai_memory/MEMORY.md`. Development only.

**Doc rule (Alex, 2026-11-20):** after every finished task and every commit block handed over, update `SESSION_STATE.md` (and MASTER_PLAN checkboxes) in the same turn so a new chat can always continue from the docs.

**Which Mac? (2026-12-02, Alex):** Alex works from two Macs and alternates. At the start of every chat, before any
other work, find out which one this is and say so in your first message:
- Chat sessions: call `get_device_info`; `deviceName` `macbookpro-home` = the **2021** Mac (`mac2021`),
  `alexs-macbook-pro-local` = the **2025** Mac (`mac2025`). Any other name: ask Alex, do not guess.
- Claude Code sessions: `cat ~/.kotodama-machine` (written by `scripts/install-wip-agent.sh`).
Then run `bash scripts/session-start.sh` (or ask Alex to) and report anything it flags: unpushed commits, being
behind, or unfinished work waiting on the other Mac's `wip/mac20xx` branch. Never apply the other Mac's WIP
unless Alex asks. **If it flags missing or outdated Python packages (Alex, 2026-12-04), say so at the very
top of your first message, before anything else, with the command to run:
`venv/bin/python -m pip install -r requirements-dev.txt`.** This happens on the Mac that did not add the
package (e.g. `pytest-xdist` on mac2025).

**Rule 0, in one line (amended 2026-12-02):** Claude Code in this repo may `git commit` on `staging`
(a hook runs the full test suite first and blocks the commit on failure); every `git push` waits for
Alex's approval. Every other AI never runs `git commit`/`git push` unless Alex explicitly asks (only
from mobile). Every commit handoff block begins with `bash scripts/git-clean.sh`. "Let's commit now"
means "give me the commands".

---

## Step 1 — Read AI_LAWS.md (mandatory, every session)

`AI_LAWS.md` contains the universal law file for this project.
It is valid for Claude, DeepSeek, and any other AI working on this codebase.
All code quality laws, session management rules, model selection guidance,
and the AI handoff protocol live there.

## Step 2 — Read GIT_WORKFLOW.md

`GIT_WORKFLOW.md` contains the complete git workflow, branch strategy, and lock-clearing procedure.
Essential for understanding: branch rules (staging vs main), vessel submodule push order,
the `git-clean.sh` script for clearing stale locks, and the pre-push hook.
Read this before any git operations or troubleshooting lock issues.

## Step 3 — Read SESSION_STATE.md

`SESSION_STATE.md` tells you exactly where the last session ended and what comes next.
It is over 10,000 lines: read only the **▶ START HERE** block at the top (e.g. `sed -n 1,60p SESSION_STATE.md`)
and older entries only when that block or the task points to them. Find the current phase and microstep
before reading any code files. When handing off, rewrite the START HERE block (do not add a second one).

## Step 4 — Read MASTER_PLAN.md (current phase only)

`MASTER_PLAN.md` contains the full phased refactor plan with atomic microsteps.
Read only the section for the current phase. Targeted reads save tokens.

## Step 5 — Read only what the current microstep requires

Each microstep in `MASTER_PLAN.md` lists which files to read.
Do not read files speculatively. Read only what is listed.

---

## Design Authority (unchanged)

Two fully isolated design systems. Never mix them.

| Context | Authority file |
|---|---|
| Engine UI (Scrying Pool / KamiSama) | `ENGINE_DESIGN.md` |
| Any vessel frontend | `instances/<vessel>/<VESSEL>_DESIGN.md` |

- Engine templates: read `ENGINE_DESIGN.md` first.
- Vessel templates: read the vessel's design doc first. If none exists, create it before writing any markup.
- CSS tokens: `instances/<vessel>/static/css/tokens.css`. No hardcoded hex values in components.
- Overrides: `instances/<vessel>/static/css/overrides.css` only. Every rule needs a `/* WHY: */` comment.

## Repo Structure

Parent repo: `github.com/alexholmesv/kotodama`
Vessel submodules under `instances/`:

| Vessel | Remote |
|---|---|
| bigyes | github.com/alexholmesv/vessel-bigyes |
| dojodesk | github.com/alexholmesv/vessel-dojodesk |
| rayfitness | github.com/alexholmesv/vessel-rayfitness |
| improvazilla | github.com/alexholmesv/vessel-improvazilla |

## Git Rules — Non-Negotiable

**Rule 0 (see `GIT_WORKFLOW.md`, amended 2026-12-02): Claude Code may commit to `staging` after the test hook passes; `git push` always waits for Alex. Any other AI hands Alex the commit/push commands (first line `bash scripts/git-clean.sh`) and never runs `git commit`/`git push` unless he explicitly asks.**

Full rules and the release procedure live in `GIT_WORKFLOW.md`. Read that file
for anything git-related. The two laws every AI must know from memory:

1. **All commits go to `staging`. This applies to vessel submodules exactly as it
   applies to the parent repo.** Never commit or push directly to `main`.
   `main` is production — for a vessel too, not just for the parent. It is only
   updated by a merge from staging after tests pass and a human has reviewed.

2. **Vessel push order.** Always push the vessel submodule before advancing
   the parent pointer. Both push to `staging`.

```bash
# Vessel change — correct order:
cd instances/<vessel>
git add <specific files>            # read `git status` first; never blind `git add -A`
git commit -m "..."
git push origin staging             # vessel → its own STAGING (never main — that's production)

cd ../..
git add instances/<vessel>
git commit -m "vessel(<vessel>): advance submodule pointer"
git push origin staging   # parent pointer → staging (NOT main)
```

> **Corrected 2026-07-31.** This snippet previously read `git push origin main`
> for the vessel, described as "vessel → its own main". That was wrong and
> directly contradicted `GIT_WORKFLOW.md` §1, which corrected the same mistake on
> 2026-07-16. Following it would have pushed a vessel straight to production from
> routine development work — the exact failure the rule above exists to prevent.
> The `git add -A` was also replaced: `GIT_WORKFLOW.md` §3 requires reading
> `git status` before staging, or you commit `.env`, `.db` and venv files.

Multiple vessels changed: push all vessels first, then one parent commit for all pointer updates.

## Security (added 2026-10-29)

`SECURITY.md` is the security standard — what's already true, known gaps, and the
pre-launch checklist every new vessel (backstagezilla included) must satisfy before
going live for real users. Read it before provisioning a new vessel, before touching
auth/session/encryption code, or whenever security comes up. It also documents what's
explicitly out of scope (payment/card processing — delegated to a future third party).

