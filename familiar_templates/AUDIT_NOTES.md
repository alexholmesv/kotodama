# Familiar Templates — Safekeeping Audit (MASTER_PLAN.md 6.5.8)

Audited `vessel_engine/` and `kotodama_admin/` on 2026-07-23 for small, already
self-contained utility functions or mini-tools that could serve as reference Familiars
(per the original request: "copy the functions in the Engine for safekeeping as fully
individual apps").

**Finding: nothing qualified.** Every route in `kotodama_admin/routes.py` (grepped in
full — login, vessel CRUD, backup/restore, redeploy, Runes, owner summoning, template
forge, audit log) is tenant/vessel administration, tightly coupled to the `vessels` and
`persons` tables, Runes decryption, and the module-flag system. `vessel_engine/`'s own
routes and db modules (roster, schedule, finance, comms, bigyes-specific challenges/
shifts/shows/trophies) are equally tenant-scoped — none of it is a standalone browser
tool that would function independently of a Vessel's tenant context. `scripts/*.py`
were checked too (not originally in scope, but the closest thing to "small utilities" in
this codebase) — all of them are backend data/provisioning scripts (export, seed,
migrate, scaffold), not user-facing webapps.

**This folder is intentionally near-empty as a result** — it holds only this audit note
and the per-Familiar documentation template (`FAMILIAR_README_TEMPLATE.md`, added in
6.5.12), not any copied engine code. If a genuine candidate turns up later (a small,
truly self-contained feature that doesn't depend on `g.tenant`/Runes/the module system),
add it here as a real reference example and update this note — don't force something in
just to have an example.

Per MASTER_PLAN.md 6.5.8's verification requirement: confirmed nothing in
`scripts/scaffold_module.py` or the Vessel deploy flow (`kotodama_admin/routes.py`'s
`conjure_vessel()`, `scripts/provision_new_instance.py`) references this folder — it's
purely a human-facing reference location, not wired into any deployment pipeline.
