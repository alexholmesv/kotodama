---
name: kotodama_theming_philosophy
description: "Core design intent for vessel CSS architecture: one swappable theme file per vessel, plus mandatory ADHD/neurodivergent mode on every view"
metadata:
  node_type: memory
  type: project
  originSessionId: 4f36a8be-7b6d-4f1b-ad87-a0b34a19e4a8
---

## One-file reskinning is the goal (user, 2026-07-16)

The `--by-` (and equivalent per-vessel) prefix on CSS custom properties is a deliberate **vessel
marker**, not incidental naming. The stated end goal: an entire vessel's visual theme should be
replaceable by swapping or regenerating a **single theme file** (tokens.css), produced in Claude
design, without touching template markup or component structure.

**How to apply:** templates should hold structure and behavior; all visual decisions (color,
type, spacing, radii, shadows) belong in the vessel's tokens.css, referenced by the vessel's own
prefixed variable names. When doing CSS/theming work on any vessel, keep this reskinning goal in
mind — avoid hardcoding values in templates or in components.css/layout.css that should live in
tokens.css instead, since that's exactly what breaks one-file reskinning. See [[phase6_start]]
for the concrete gaps found in bigyes/rayfitness that violate this (duplicate token systems,
hardcoded hex still in templates).

## ADHD / neurodivergent mode is mandatory on every view (user, 2026-07-16)

User explicitly restated: "we need to build in an ADHD mode in every view." This is not optional
scope — it's Phase 7 in MASTER_PLAN.md (`accessibility_mode` DB column, `nd_mode` renderer
context, `data-mode="nd"` attribute, `nd-mode.css` scoped rules), and the CSS chain in every
vessel's base template already reserves a slot for `nd-mode.css` between `layout.css` and
`overrides.css` for this reason. When scoping any new page/view/template, plan for nd-mode
support from the start rather than bolting it on later.
