# FAMILIARS.md — Kotodama Independent Webapp Hosting

# This is the canonical spec for Familiars (Phase 6.5, MASTER_PLAN.md). Read this file in full
# before writing any Phase 6.5 code. Where this file says LOCKED, the decision is final — use it
# without re-litigating. Where it says PROPOSED, it is this author's recommendation, not yet
# confirmed by the project owner — flag it again before building on it.

---

## 0 — What a Familiar is

A **Familiar** is a small, self-contained webapp (game, quirky toy, light productivity tool)
hosted by Kotodama at its own URL, built from uploaded and/or Claude-authored HTML/CSS/JS. A
Familiar is **not** a Vessel: no CMS scaffolding, no tenant database, no module system, no Runes,
no Arcana Tier, and — critically — no trust relationship with Kotodama or any Vessel. Persistence,
if any, is client-side only (localStorage/IndexedDB in the visitor's own browser). Kotodama's role
is purely hosting: resolving a subdomain to a folder and serving bytes.

**LOCKED** (confirmed 2026-07-23, recorded in MASTER_PLAN.md Phase 6.5):
- Name: **Familiar** (not "Independent Spirit").
- Display name: `"{Familiar Name} - {Project Name}"`, e.g. `"Abraxas - Tarot Reading"`. Project
  Name is always user-typed; Familiar Name defaults to a procedurally generated word, editable
  anytime.
- Folder location: new top-level `familiars/<slug>/` tree, sibling to `instances/`.
- Git: each Familiar is its own plain git repo, **not** a Kotodama submodule.
- Avatar: AI-generated creature/animal art, consistent style, never cartoony/kawaii, rerollable
  anytime alongside the name via a dedicated edit view.
- Navigation: Familiars get their own top-level Scrying Pool sidebar section and deployment flow,
  fully separate from the Vessel conjure dialog.

Everything below exists to answer the follow-up requirement: **a Familiar must never be usable to
attack Kotodama or a Vessel** — not via a browser exploit, not via the upload endpoint, not via
anything a careless or malicious Familiar author (human or AI) writes.

---

## 1 — Security architecture (read this section first, it's the crux of the phase)

### 1.1 Origin isolation — subdomain scheme

**LOCKED**: each Familiar is served on its own subdomain, in a `familiars.` sub-namespace kept
distinct from Vessel subdomains:

```
<slug>.familiars.<base-domain>          # production, e.g. abraxas-tarot-reading.familiars.kotodamaapp.com
<slug>.familiars.lvh.me:5004            # local dev — lvh.me wildcards arbitrary subdomain depth
                                         # to 127.0.0.1, no DNS setup needed locally
```

This mirrors the pattern already used for Vessels (`bigyes.lvh.me:5004` / `bigyes.<domain>`,
resolved today by `resolve_tenant()` in `app.py` lines 86–99), but under a namespace a Vessel
subdomain can never collide with.

**Production infra prerequisite (PROPOSED, not yet actioned)**: the existing wildcard DNS entry
that routes `*.<base-domain>` to the Render service presumably already covers one level of
subdomain (that's how `bigyes.<domain>` works today). A **second wildcard entry for
`*.familiars.<base-domain>`** (or a wildcard that covers two levels) will likely be needed at the
DNS/Render level before this works in production. This is an infrastructure action outside the
codebase — confirm current DNS config before 6.5.5 ships to production. Not needed for local dev.

### 1.2 Session-cookie safety — verified against current code, not assumed

**Finding (verified 2026-07-23 by reading `app.py` in full and grepping the entire repo for
`SESSION_COOKIE`)**: no match anywhere in the codebase. `app.py` never sets
`app.config['SESSION_COOKIE_DOMAIN']` (or any other `SESSION_COOKIE_*` key). Flask's default for
an unset `SESSION_COOKIE_DOMAIN` is a **host-only cookie** — the browser will not send it to any
subdomain other than the exact host that set it. This means, as the code stands today, a Familiar
on `abraxas-tarot-reading.familiars.<domain>` already cannot receive Kotodama's or a Vessel's
session cookie via the browser's own same-origin cookie handling, independent of anything built
in this phase.

**This is a fact about the code as read today, not a guess — but it is also fragile**: if anyone
ever adds `SESSION_COOKIE_DOMAIN = '.<base-domain>'` in the future (a common, easy-to-reach-for
"fix" for some unrelated cross-subdomain-login feature), this guarantee silently breaks. **Action
required in 6.5.13**: add a regression test asserting `app.config.get('SESSION_COOKIE_DOMAIN')` is
`None` (or, if it's ever intentionally set, that it is scoped narrowly enough to exclude
`familiars.<domain>`) — so this can never regress unnoticed.

### 1.3 Tenant-resolution bypass for Familiar hosts

`resolve_tenant()` in `app.py` (before_request hook) runs on every request except admin-path
requests, splits `request.host` on `.`, and looks up the first label against the `vessels` table.
For a Familiar host like `abraxas-tarot-reading.familiars.<domain>`, the first label is the
Familiar's own slug, which will never match a row in `vessels` — so `g.tenant` correctly stays
`None` and nothing breaks. That said, relying on "it happens to fall through safely" is weaker
than an explicit bypass. **PROPOSED for 6.5.5**: add an explicit early return in `resolve_tenant()`
for Familiar hosts, mirroring the existing admin-path bypass:

```python
host = request.host.split(':')[0]
labels = host.split('.')
if len(labels) >= 2 and labels[1] == 'familiars':
    return  # Familiar hosts never resolve a Vessel tenant — no DB lookup at all
```

This is belt-and-suspenders: it turns "safe by accident" into "safe by construction," and saves a
DB query on every Familiar page load.

### 1.4 Content-Security-Policy

**LOCKED (permissive, decided 2026-07-23)**. Exact header value for every response served by the
Familiar blueprint (6.5.5):

```
Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline';
style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:;
connect-src 'self'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'
```

- `script-src`/`style-src 'self' 'unsafe-inline'` — inline `<script>`/`<style>` blocks work
  unmodified, so simple single-file uploaded or Claude-authored apps don't need to be split into
  separate files. Deliberately **no** `'unsafe-eval'` — nothing in the stated use case (games,
  toys, light productivity tools) requires `eval()`, and it's a meaningfully larger attack surface
  to grant by default.
- `connect-src 'self'` — same-origin only. Combined with subdomain isolation (1.1), this makes any
  `fetch`/`XHR`/WebSocket from a Familiar's JS back into Kotodama or a Vessel impossible by
  construction (different origin, no CORS grant exists to allow it) — no explicit domain
  blocklist is needed or maintained.
- `img-src`/`font-src 'self' data:` — allows the Familiar's own avatar/assets plus common
  base64-embedded images/fonts, without opening arbitrary cross-origin loads.
- `frame-ancestors 'self'` — a Familiar can only be iframed by itself, blocking both directions
  of the iframe-phishing concern (Kotodama framing a Familiar, or vice versa, or one Familiar
  framing another).

**Already true today, for free**: `app.py`'s global `apply_security_headers` (lines 132–141,
runs on every response app-wide via `@app.after_request`) already sets
`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, and
`Permissions-Policy`. `X-Frame-Options: SAMEORIGIN` already gives Familiar responses the same
same-origin-only framing protection as the CSP `frame-ancestors` directive above (belt-and-
suspenders, not redundant — CSP is the modern mechanism, `X-Frame-Options` is the older one
respected by some legacy contexts). The Familiar blueprint inherits this hook automatically since
it's registered at the app level, not per-blueprint — no extra work needed for those four headers.

### 1.5 Upload hygiene (baseline practice, not "active scanning")

**LOCKED**: content vetting is passive-isolation-only — uploaded code is never scanned for
suspicious patterns (that option was explicitly declined). The following is ordinary safe-upload
practice, distinct from scanning, and applies regardless:

- **File-extension allowlist** (PROPOSED exact list, confirm before 6.5.6):
  `.html`, `.htm`, `.css`, `.js`, `.json`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.svg`, `.webp`,
  `.woff`, `.woff2`, `.ttf`, `.ico`, `.txt`. No server-executable extension (`.py`, `.php`, `.cgi`,
  `.sh`, `.pl`, etc.) is ever accepted, regardless of future allowlist edits — enforce this as a
  hard-coded denylist check in addition to the allowlist, so a misconfigured allowlist can't
  silently reopen it.
- **Path-traversal protection**: sanitize the uploaded filename (reject `..`, leading `/`,
  null bytes), then resolve the final write path with `os.path.realpath()` and confirm it is a
  descendant of that Familiar's own `familiars/<slug>/` folder before writing — reject anything
  that resolves outside it.
- **Server-side execution: never**, under any circumstance, does anything under `familiars/`
  execute server-side. Flask serves bytes, full stop — this is a zero-exception rule from
  MASTER_PLAN.md's Security decisions and is restated here because it's the one rule this whole
  design depends on.

### 1.6 Resource limits

**LOCKED**: explicitly deferred. No file-size, total-storage, or upload-rate caps in this phase —
a deliberate scope cut for a personal-hosting context. Revisit only if it becomes a real problem.

---

## 2 — Folder & git contract

- `familiars/<slug>/` is a plain, standalone git repository — **not** a Kotodama submodule, not
  registered in `.gitmodules`, no relationship to Kotodama's or any Vessel's git history. None of
  GIT_WORKFLOW.md's submodule push-order rules, staging/main discipline, or pre-push hook apply to
  it.
- **`.gitignore`** (updated as part of this microstep, see below): Kotodama's own repo must never
  track the *contents* of `familiars/*/` — each Familiar's nested `.git/` would otherwise create
  the exact nested-repo confusion the plain-repo decision was meant to avoid. This mirrors the
  existing `instances/*/` pattern (line 32 of `.gitignore`), which already excludes vessel
  submodule contents from being double-tracked by the parent.
- Kotodama's own repo commits only the `familiars` registry row (2.1) and the fact that the
  top-level `familiars/` directory exists — never a Familiar's actual file contents.
- `slug` validation: reuse the existing pattern from `scripts/provision_new_instance.py`
  (`^[a-z0-9][a-z0-9\-]{1,48}[a-z0-9]$`) for consistency and because it's already proven safe for
  filesystem/subdomain use.

---

## 3 — Registry schema (drafted here, created in 6.5.1)

A new `familiars` table in the Scrying Pool's platform DB (`kotodama.db`, opened via
`database.open_platform_db()` — the same DB `vessels` lives in, per
`shared_backend/services/tenant_service.py`). Deliberately a **separate table**, not a row in
`vessels` with a type flag — a Familiar must never be able to accidentally satisfy code written to
expect a Vessel (Arcana Tier, Runes, module system, etc. do not apply and should not need a
guard-check everywhere Vessel code runs).

| Column | Type | Notes |
|---|---|---|
| `id` | TEXT (uuid) | primary key, same convention as `vessels.id` |
| `slug` | TEXT, unique | filesystem folder name + subdomain label |
| `familiar_name` | TEXT | e.g. "Abraxas" — procedurally generated, user-editable |
| `project_name` | TEXT | e.g. "Tarot Reading" — always user-typed |
| `folder_path` | TEXT | relative path, `familiars/<slug>` |
| `avatar_asset_path` | TEXT | see §4.2 — stored **outside** the Familiar's own repo |
| `avatar_generation_prompt` | TEXT | the literal prompt used, for regeneration/debugging |
| `created_at` | TEXT (ISO) | |
| `health_status` | TEXT | `'ok'` \| `'missing_folder'` |
| `last_health_check` | TEXT (ISO) | |

`display_name` is **computed** (`f"{familiar_name} - {project_name}"`), never stored redundantly —
one source of truth, no risk of the two drifting apart after a rename.

---

## 4 — Naming & avatar generation

### 4.1 Procedural name generator (built in 6.5.2)

**PROPOSED data-file format** — a prefix/suffix combinatorial generator, the classic simple
approach for this kind of naming (not a fixed list of whole names, so the space is large and
non-repetitive):

```json
// vessel_engine/familiars/name_fragments.json
{
  "prefixes": ["Abra", "Vex", "Mor", "Lil", "Zar", "..."],
  "suffixes": ["xas", "gana", "ith", "amoth", "ok", "..."]
}
```

The generator picks one prefix + one suffix at random and joins them (e.g. `Abra` + `xas` →
`Abraxas`). Curating the actual fragment lists for the right occult tone (evocative, not
gibberish, not literal real-world demon names to keep it tasteful) is 6.5.2's own work, not
decided here — this section only fixes the *format* of the data file (AI_LAWS Law 5: no fragment
list hardcoded in logic).

### 4.2 Avatar generation (built in 6.5.3)

**PROPOSED, needs explicit confirmation before 6.5.3 is implemented** — I have not verified which
image-generation API/vendor is already available to this project (account, API key, existing
usage elsewhere in the codebase). A grep of the repo found no existing image-generation
integration to reuse. Do not treat the following as decided:

- **Vendor**: needs a real decision — options include a hosted diffusion API (e.g. Stability AI)
  or another provider you already have API access to. This has an ongoing per-image cost and
  requires an API key in `.env` (e.g. `FAMILIAR_AVATAR_API_KEY`) — confirm which provider before
  writing 6.5.3's integration code.
- **Prompt template (PROPOSED draft, to be refined against actual output)**:
  > "A single [creature/animal] rendered as a clean vector-style illustration, muted earthy
  > palette, subtle occult/mystical linework accents, centered on a plain background, no text, no
  > cartoon proportions, no kawaii/chibi style — tone should read as a tasteful familiar-spirit
  > companion illustration, not a children's character."

  The bracketed `[creature/animal]` slot is filled from a small curated species list (raven,
  black cat, toad, moth, owl, fox, etc.) chosen at generation time, same combinatorial spirit as
  the name generator. The rest of the prompt is fixed across every Familiar — that fixed remainder
  is what enforces visual consistency; do not vary it per-Familiar.
- **Storage**: `avatar_asset_path` points **outside** the Familiar's own git repo — proposed
  convention `kotodama_admin/static/familiar_avatars/<slug>.png`. Reasoning: the avatar is Scrying
  Pool UI chrome (shown in the sidebar/menu card), not part of the hosted webapp itself. Storing
  it Kotodama-side also means the avatar (and the Familiar's name/card) keep rendering correctly
  even if the user deletes the Familiar's own folder — the health-check warning badge (6.5.11)
  shows a broken-status card with its name and avatar intact, rather than a card with nothing to
  render.
- **Failure handling**: a failed/timed-out generation call must never block Familiar creation —
  fall back to a neutral placeholder image (a static asset shipped with Kotodama, not generated),
  and allow regeneration later via the edit view (6.5.7).

---

## 5 — Isolation contract (Kotodama-side)

- Kotodama holds **no foreign key** from any other table to `familiars`, and **no code path** that
  requires a Familiar's row or folder to exist in order to function. Nothing in `vessel_engine/`
  or `kotodama_admin/` outside the Familiar-specific modules built in this phase should ever
  `JOIN` against or depend on `familiars`.
- A missing `folder_path` (deleted by the user outside Kotodama) degrades to a `health_status =
  'missing_folder'` dashboard warning badge (6.5.11) — never a 500, never an unhandled exception,
  never a crash that affects any other Familiar, Vessel, or the engine itself. This is the literal
  "Kotodama wouldn't feel a tickle" requirement from the original request.

---

## 6 — Claude awareness (implemented in 6.5.9)

When an AI is working inside `familiars/<slug>/`, the Kotodama Session Start Protocol
(AI_LAWS.md §1 — read CLAUDE.md → AI_LAWS.md → GIT_WORKFLOW.md → SESSION_STATE.md →
MASTER_PLAN.md) does **not** apply. No git submodule rules, no design-authority lookup, no
Sacred Vernacular requirement. Read only that Familiar's own local doc (copied in from
`familiar_templates/FAMILIAR_README_TEMPLATE.md`, 6.5.12) and work directly on its files. The
carve-out must be defined by folder path, not inference, so an incoming AI session can tell
instantly which protocol applies.

---

## 7 — Open items still needing explicit confirmation before they're built on

1. **Image-generation vendor + API key** (§4.2) — not yet chosen.
2. **Production DNS wildcard for `*.familiars.<base-domain>`** (§1.1) — not yet actioned, and its
   current status wasn't verified as part of this doc (it's a Render/DNS-console fact, not
   something readable from the repo).
3. **Exact file-extension allowlist** (§1.5) — drafted above, not yet reviewed against real
   Familiar use cases.
4. **Occult-register name fragments and creature-species list content** (§4.1, §4.2) — format is
   fixed here; the actual curated word/species lists are 6.5.2/6.5.3's own work.

---

*Written 2026-07-23, as MASTER_PLAN.md microstep 6.5.0. Security findings in §1.2–1.3 verified by
reading `app.py` in full and grepping the repository; not carried forward from assumption.*
