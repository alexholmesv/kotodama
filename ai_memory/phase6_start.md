---
name: phase6_start
description: "Phase 6 CSS architecture — verified per-vessel status as of 2026-07-16 (bigyes/dojodesk/rayfitness); largely superseded by SESSION_STATE.md Sessions 8-10, see note at top"
metadata:
  node_type: memory
  type: project
  originSessionId: 4f36a8be-7b6d-4f1b-ad87-a0b34a19e4a8
---

## SUPERSEDED — read SESSION_STATE.md (in-repo) first, not this file, for current status 🟡 2026-08-19

This file is a 2026-07-16 snapshot. A lot has happened since, tracked in the repo's own
`SESSION_STATE.md` (which this project memory does not duplicate — read it from the repo each
session, it's the authoritative live doc per `Claude.md`'s own reading order):
- Phase 6.3b (admin.html inline-style → Tailwind cleanup) is now **fully done** — 6.3b-1 through
  6.3b-6, all committed/pushed/browser-verified (Sessions 8-9, 2026-07-31 to 2026-08-11).
- **6.10** (header avatar not updating after Config save — see below) is **implemented**
  (Session 10, 2026-08-19): both stacked bugs fixed, regression test added, full suite green
  (69 passed). Pending only the user running the handoff commit commands from their terminal.
- Two open, non-blocking triage items for the project owner: **6.11** (dead `show_section`/
  `mock_preview` branches in admin.html) and **6.12** (ticket-tier add/render field-name
  mismatch, `undefined × €NaN`).
- **Next microstep once 6.10 is committed: 6.3c** (`classes.html`, 330 `style=` occurrences).
- DojoDesk/RayFitness status below (blocked reimport / demo-only theme split) is still accurate
  as of Session 9 — unchanged.

The per-vessel detail below (BigYes gaps, DojoDesk block, RayFitness split) is still useful
background and largely still true; just know Phase 6.3-onward progress isn't reflected in it.

---

## Phase 6 Status — CORRECTED 2026-07-16 (Session 5)

Earlier versions of this memory and of `SESSION_STATE.md` claimed Phase 6 was "100% complete"
across all three vessels. That was not true. Verified per-vessel status below — trust this over
older "complete" claims until re-verified again.

### BigYes — mostly wired, real gaps remain
- `tokens.css`, `tailwind.config.js`, `overrides.css` exist and are committed.
- `base.html` correctly links the full chain: tokens → components → layout → nd-mode → overrides.
- **Gap**: `components.css` and `layout.css` are committed but **empty (0 bytes)** — the link
  resolves, but there's no actual CSS in them yet. Writing real content is deferred (see
  [[kotodama_critical_rules]] — AI_LAWS Rule S2 caps a microstep at ~250 lines; this needs its own
  properly scoped microstep, not an improvised pass). **Update**: resolved same day via Phase 6.9
  (relocation of base.html's inline styles) — see the 6.9 note further down.
- **Gap**: raw hex values remain in templates despite "440 → 0, 100%" claims: admin.html (41),
  comms.html (27), profile.html (41), classes.html (14), ensemble_room.html (11), reports.html (8),
  login.html (7). Some are legitimate (per-user avatar tint gradients, generated dynamically, not
  design tokens) — the rest are genuinely unconverted. **Update**: admin.html's raw hex/inline-style
  cleanup is now done via Phase 6.3b (see top-of-file note) — the counts here are stale for that file.

### DojoDesk — BLOCKED, needs full external reimport
Currently stuck mid-`git cherry-pick` with an unresolved conflict on `tokens.css`, colliding with
a commit already in its own history (`8b3179e`). User confirmed the actual root cause: a prior AI
session accidentally replaced dojodesk's real project content with a template. The fix is a full
reimport from an external repo — a separate future task, not something to patch via conflict
resolution. **Do not touch dojodesk's git state until the reimport happens.** (Still true as of
Session 9, 2026-08-11.)

### RayFitness — demo vessel, will be deleted; theme system is split in two
`tokens.css` + `tailwind.config.js` exist and define a proper build-based warm "paper" palette
(`--bg: #F7F6F5`, etc.) — but they are **never referenced** by `base.html`, which instead still
loads the Tailwind CDN script (`<script src="https://cdn.tailwindcss.com">`) with its own inline
JS config defining an unrelated dark gym theme (`bg-gray-950`, `var(--orange-100)`, `var(--primary)`
— variable names that don't exist in tokens.css at all). No `<link>` to any of tokens/components/
layout/overrides/nd-mode anywhere in the file.

**User confirmed (2026-07-16): RayFitness is just a demo. It will eventually be deleted, and its
content reused to build a reusable "gym" vessel template.** Given that, reconciling the two theme
systems is low priority — don't invest design effort here without checking with the user first,
and don't assume either palette is "correct" for a future real gym client. (Still true as of
Session 9.)

### Next (stale — see top-of-file note for current next step)
Phase 6.8 (test suite + visual inspection) is the open next step. Per user direction 2026-07-16:
run the existing test suite first; treat authoring real CSS content (bigyes components/layout.css)
and reconciling rayfitness's theme split as separately-scoped future work, not something to do
inline as part of "finishing Phase 6."

### Update — same session, later (2026-07-16)
Did continue into Phase 6.9 same day: moved bigyes `base.html`'s inline `<style>` block into
`tokens.css`/`components.css`/`layout.css` (mechanical relocation, same values). User visually
verified on localhost:5004 — no regressions from the move. Follow-up items still open: the
unprefixed legacy tokens (--bg, --ink, --success-green, etc.) still need consolidating to --by-*
to match [[kotodama_theming_philosophy]]; rayfitness's theme split still unresolved.

**New context from user:** BigYes itself is destined to become a reusable "theatre" template
eventually (same pattern as rayfitness → "gym" template) — user wants BigYes fully working first
("make sure everything in BigYes is working perfectly before we copy everything into the theatre
template"). Known open bug: **volunteer shifts feature isn't working properly** — not investigated
yet, flagged by user during today's visual check, unrelated to the CSS relocation. **Update**: this
was root-caused and fixed 2026-07-21 (Phase 6.9c, per SESSION_STATE.md) — routes existed only in
dead `routes_old.py`, never migrated during the Phase 2/5 decomposition. Revisit before BigYes gets
templatized was the original framing; that specific bug is now closed.
