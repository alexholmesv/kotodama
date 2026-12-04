---
name: feedback-ask-clarifying-questions
description: "User wants 3-5 clarifying questions before/during non-trivial planning or design work, not just a proposal with flagged open calls"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 8740e101-47b9-46bd-b27d-271018648587
  modified: 2026-07-23T12:00:53.620Z
---

Always ask 3-5 clarifying questions to confirm alignment before (or alongside) doing non-trivial
planning, design, or architecture work — don't just make judgment calls and flag them as "open
questions" inside the deliverable.

**Why:** Said explicitly after I added Phase 6.5 (Familiars — independent webapp hosting,
[[kotodama_theming_philosophy]]) to MASTER_PLAN.md by making several unilateral design calls
(naming: "Familiar" vs. user's "Independent Spirit"; folder location: new top-level `familiars/`
vs. `instances/`; git-repo-per-Familiar or not) and only surfacing them as flagged decisions in
the written plan rather than asking upfront. The work was well-received ("wonderful") but the user
wants the questions asked *before* landing on a direction, not baked into the output as caveats.

**How to apply:** Before starting a plan/design/architecture task in this project (Kotodama) —
and likely a good default in Cowork generally — pause and ask 3-5 concrete multiple-choice-style
questions (via AskUserQuestion) covering the genuinely ambiguous decision points, even in
auto-mode where the bias is normally to proceed without stopping. This overrides the general
auto-mode instinct to "make the reasonable call and keep going" specifically for planning/design
work in this project.
