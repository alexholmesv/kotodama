# AI_LAWS.md — Kotodama Universal AI Contract
# Valid for: Claude, DeepSeek, or any AI working on this codebase.
# This file is the single source of truth for AI behaviour on this project.
# Read this before touching any file.
# GIT RULE 0 (GIT_WORKFLOW.md, amended 2026-12-02): Claude Code may `git commit` on staging after the test hook passes; `git push` always waits for Alex.
# Every other AI never runs `git commit`/`git push` unless Alex explicitly asks; it hands him the commands, first line `bash scripts/git-clean.sh`.

---

## 0 · Project Identity

- **Name**: Kotodama (言霊)
- **What it is**: A Flask-based multi-tenant CMS engine. Each client instance is called a **Vessel**.
- **Stack**: Python 3.11 / Flask 3.x / SQLite (dev) / PostgreSQL (prod) / Tailwind CSS / Jinja2
- **Port**: 5004 (local). Never change this.
- **Deployment**: Render.com via Gunicorn.
- **Canonical glossary**: See `architecture.md` → Sacred Vernacular section.
  Always use domain terms (Vessel, Runes, Scrying Pool, etc.) in code, comments, and docs.

---

## 1 · Session Start Protocol

Run these commands at the start of every session, without exception:

```bash
bash scripts/git-clean.sh
git fetch origin
git status          # must be clean before any work
git log --oneline -5
```

Then read in this order:
1. `AI_LAWS.md` (this file) — laws and session rules
2. `SESSION_STATE.md` — where we left off, what is next
3. `MASTER_PLAN.md` — the full plan; find the current phase and microstep
4. Only then read the files relevant to the current microstep

Do not read files speculatively. Targeted reads only.

---

## 2 · Code Quality Laws

These are non-negotiable. Any code that violates them is rewritten before commit.

**Law 1 — No function longer than 50 lines.**
If approaching 50 lines, it is doing more than one thing. Split it.
Exception: SQL query builders — flag with `# LONG: SQL builder — [reason]`.

**Law 2 — No file longer than 400 lines.**
A file exceeding 400 lines is a module disguised as a file. Split by domain.

**Law 3 — Every function has one job, named after that job.**
If the name requires "and", it needs to be two functions.
Forbidden names: `handle_data`, `process_request`, `do_thing`, `manage_x`.

**Law 4 — No unused imports.**
Every import earns its place. Remove unused ones. Never comment them out.

**Law 5 — No hardcoded values in logic.**
Magic strings and numbers go into named constants at the top of the module or pulled from config.
`if status == 'active'` — fine, domain term.
`if timeout == 86400` — forbidden. Use `SESSION_TIMEOUT_SECONDS = 86400`.

**Law 6 — SQL is always parameterised.**
`cursor.execute("SELECT * FROM t WHERE id = ?", (id,))` — correct.
f-string or `.format()` in SQL — instant reject, no exceptions.

**Law 7 — Error handling is explicit, never silent.**
No bare `except: pass`. Every exception either raises, logs with context, or is handled with
a comment explaining the intentional suppression.

**Law 8 — Dead code is deleted, not commented out.**
Commented-out code without a `# TODO(YYYY-MM-DD): [reason]` is deleted on sight.

**Law 9 — Code reads like it was written by a careful engineer, not generated.**
Before committing: would a senior engineer reading this for the first time understand
exactly what it does and why? If not — better naming, better structure, targeted comment.
Not more comments. Better code.

**Law 10 — Vessel logic never bleeds into the engine.**
`if tenant['vessel_slug'] == 'bigyes':` inside engine code = automatic refactor.
Vessel-specific logic lives in `instances/<vessel>/overrides/`.

**Law 11 — No hardcoded strings in any template.**
Every visible string in every `.html` file goes through `{{ _('...') }}` or
`{% trans %}...{% endtrans %}`. No exceptions. Button labels, nav items, error messages,
placeholders — all of it. Run `bash scripts/babel_sync.sh <slug> all` after any template change.

---

## 3 · Slop Tells — Automatic Rewrites

If any of the following appear in generated code, rewrite before committing:

| Pattern | Fix |
|---|---|
| Variable named `data`, `info`, `result`, `stuff`, `thing` | Name what it actually holds |
| Nested ternary expressions | Explicit if/else |
| Function returns different types depending on a condition | Two functions or a typed Union return |
| Docstring that restates the function signature | Document edge cases, param constraints, return shape |
| `try/except Exception: return None` | Let it raise, or log and re-raise |
| Business logic inside a Jinja template | Move decision to route or renderer |
| Copy-pasted blocks differing by one variable | Extract shared function, pass the variable |

---

## 4 · Documentation Standard

**In-code (AI-facing) — lean:**
```python
# ── Section Header ─────────────────────────────────────────
def get_clients(tenant: dict, include_inactive: bool = False) -> list[dict]:
    """Return persons with client-type identity for this vessel.

    Args:
        tenant: vessel dict from g.tenant (requires vessel_slug, vessel_db_path)
        include_inactive: include is_active=0 rows when True
    Returns:
        list of row dicts, ordered full_name ASC
    """
```

Rules:
- Section headers: `# ── Name ───` (one line, scannable)
- Docstrings: purpose + Args + Returns. No filler sentences.
- Inline comments only on non-obvious logic: guards, migrations, known race conditions.
- Never restate what the signature already says.

**Human-facing docs** (`ENGINEER_REFERENCE.md`, `MODULES_HUMAN.md`):
- Full prose, examples, AI prompt guides, gotchas.
- Never loaded into AI context windows — too large.
- Referenced only by humans.

---

## 5 · Architecture Rules

**CSS:**
- All design tokens live in `instances/<vessel>/static/css/tokens.css` as CSS custom properties.
- Tailwind config per vessel maps utility classes to those variables.
- No hardcoded hex values in component markup.
- Override rules live exclusively in `instances/<vessel>/static/css/overrides.css`.
- Every line in `overrides.css` has a `/* WHY: ... */` comment above it.

**Module system:**
- Every feature lives in `vessel_engine/modules/<feature>/`.
- Module contract: `__init__.py` (MODULE_ID, DEFAULT_CONFIG), `db.py`, `routes.py`, `tests/`, `MODULE.md`.
- Feature flags stored in vessel Runes under `features.<module_id>`.
- Engine modules are vessel-agnostic. Vessel overrides live in `instances/<vessel>/overrides/`.

**Git — two rules, both non-negotiable:**
1. All work commits to `staging`. Never commit or push directly to `main`.
   `main` is production — it is only updated by a `git merge --no-ff staging`
   after tests pass and the human has reviewed.
2. Vessel submodule push order: push the vessel first, then advance the parent
   pointer on `staging`. Reversing this order breaks Render deploys.
See `GIT_WORKFLOW.md` for full rules and the release procedure.

---

## 6 · Session Management Rules

**Rule S1 — Atomic microsteps.**
Work from `MASTER_PLAN.md` one microstep at a time. Complete, verify, commit — then move to the next.
Never start a microstep you cannot finish in one response.

**Rule S2 — Estimate before starting.**
Before beginning any microstep, count the affected lines. If the change exceeds ~250 lines of new/modified
code, split the microstep further. Write the split into `MASTER_PLAN.md` before executing.

**Rule S3 — Commit at every microstep boundary.**
Every completed microstep ends with a git commit. Commit message format:
`phase(<N>.<M>): <what changed> — <one-line why>`
Example: `phase(1.2): move roster CRUD to vessel_engine/db/roster.py — Phase 1 decomposition`

**Rule S4 — Update SESSION_STATE.md at every commit.**
After committing, update `SESSION_STATE.md` with:
- Last completed microstep
- Next microstep
- Any blockers or open notes
This file is what the next AI session reads first.

**Rule S5 — Never leave work mid-microstep.**
If token or usage limits are approaching, do not start the next microstep.
Instead: commit whatever is complete, update `SESSION_STATE.md`, and stop cleanly.
A clean stop at a boundary is always better than a half-finished file.

**Rule S6 — Verify before moving on.**
Every microstep has a verification step. Do not skip it. If verification fails, fix it before
updating `SESSION_STATE.md` or starting the next microstep.

---

## 7 · Model Selection Guide

Use the cheapest model that can do the job correctly. Speed is not a priority.

| Task type | Model tier |
|---|---|
| Reading files, searching, grep | Cheapest available |
| Writing documentation, MODULE.md, comments | Cheapest available |
| Simple CRUD functions (< 30 lines) | Cheapest available |
| Writing or updating tests | Cheapest available |
| babel_sync, script execution | Cheapest available |
| Multi-file refactoring (moving functions between files) | Mid-tier |
| New route handlers with auth + validation | Mid-tier |
| Complex DB migrations or schema design | Mid-tier |
| Architectural decisions, new module design | Mid-tier |
| CSS architecture, Tailwind config | Mid-tier |
| Critical security review | Highest available |

When in doubt: use cheaper. A slower, cheaper session that produces correct code is better than
a fast, expensive one that produces something that needs a rewrite.

---

## 8 · AI Handoff Protocol

This protocol ensures zero divergence between Claude, DeepSeek, or any other AI working on this codebase.
Every AI must understand: **the codebase is the source of truth, not the AI's memory.**

### Starting a new session (any AI):

1. Run the Session Start Protocol (Section 1 above).
2. Read `SESSION_STATE.md` — this tells you exactly where to pick up.
3. Read the current microstep in `MASTER_PLAN.md`.
4. Read only the files listed under "Files to read" for that microstep.
5. Execute the microstep. Do not improvise scope.

### Handing off mid-session:

If a session ends before a microstep completes:
1. Do not commit partial work unless the partial state is syntactically valid and imports resolve.
2. Update `SESSION_STATE.md` with status `IN PROGRESS` and a note describing exactly what is done
   and what remains.
3. The next AI reads `SESSION_STATE.md`, understands the partial state, and completes the microstep
   before moving on.

### What every AI must know:

- This project uses the Sacred Vernacular. Use it. Never say "tenant" when you mean "Vessel".
- The engine is `vessel_engine/`. Vessel-specific code is `instances/<vessel>/`.
- `MASTER_PLAN.md` is the roadmap. `SESSION_STATE.md` is the bookmark. `AI_LAWS.md` is the law.
- No AI has special authority. Claude and DeepSeek are peers on this codebase.
  Whichever is running a session follows the same laws.

### Divergence prevention:

- All AI context is derived from files in the repo, not from conversation history.
- If an AI session produces a decision (architectural, naming, behavioural), it must be written
  into the appropriate document before the session ends. Decisions that live only in chat are lost.
- When switching AI: the incoming AI reads the repo state, not a summary from the outgoing AI.
  The repo is the handoff.

---

## 9 · Forbidden Actions

No AI working on this project may:
- Rewrite a file in its entirety when a targeted edit suffices.
- rm -rf a vessel, vessel folder or vessel database at any point in time. This is critical.
- Add a dependency to `requirements.txt` without a comment explaining why and what it replaces.
- Rename a function, route, or table that is referenced by vessel templates without updating all references in the same microstep.
- Commit or push directly to `main` for any reason. `main` is production.
- Push the parent repo pointer before the vessel submodule is pushed.
- Merge vessel-specific logic into engine files.
- Leave a `TODO` without a date and owner: `# TODO(YYYY-MM-DD): description`.
- Add an endpoint without a corresponding test.
- Modify `tokens.css` or `tailwind.config.js` of one vessel while working on another.

---

*Last updated: 2026-06-09*
*This file is maintained by whoever last made a structural decision. Keep it current.*
