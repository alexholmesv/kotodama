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

**REVISED 2026-07-23, after the initial draft of this doc.** Original proposal was a dedicated
`familiars.` sub-namespace (`<slug>.familiars.<domain>`) specifically to guard against a
*future* risk: if Kotodama's session cookie were ever broadened to `Domain=.kotodamaapp.com`,
every subdomain would receive it. **That reasoning was wrong and is corrected here rather than
quietly dropped**: browser cookie-domain matching is a suffix match over labels — a cookie set
with `Domain=.kotodamaapp.com` applies to *every* subdomain at *any* depth ending in
`kotodamaapp.com`, including `abraxas.familiars.kotodamaapp.com` just as much as
`abraxas.kotodamaapp.com`. The extra `familiars.` label would not actually have blocked that
scenario. Given that, and given the project owner doesn't currently have (and doesn't want to add)
a second-level wildcard in Render, there is no real security case for the extra namespace level.

**LOCKED (superseding the above)**: Familiars use the exact same subdomain pattern as Vessels —
no dedicated sub-namespace, no new DNS wildcard needed:

```
<slug>.kotodamaapp.com          # production — identical pattern to bigyes.kotodamaapp.com
<slug>.lvh.me:5004              # local dev, same as Vessels today
```

This reuses the wildcard DNS/Render config that already routes `*.kotodamaapp.com` to the Kotodama
service for Vessels — no new infrastructure action required.

**What this does change: slug collision risk.** Because Vessels and Familiars now share one flat
subdomain namespace, a slug can only ever belong to one of them. **New requirement for 6.5.1 and
6.5.4**: validate a candidate Familiar slug against *both* `vessels.vessel_slug` and
`familiars.slug` before allowing creation (and the reverse check must already exist, or be added,
on the Vessel-provisioning side) — reuse the uniqueness-check pattern already in
`shared_backend/services/tenant_service.py`/`scripts/provision_new_instance.py`'s
`validate_inputs()`, extended to also check the `familiars` table.

The actual cookie-isolation guarantee (§1.2) is unaffected by this change — it was never about
subdomain depth, it's about the cookie being host-only today, and the regression test in 6.5.13
is what protects that guarantee going forward, not the namespace.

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

### 1.3 Tenant-resolution vs. Familiar-resolution — updated for the flat-subdomain scheme

`resolve_tenant()` in `app.py` (before_request hook) runs on every request except admin-path
requests, splits `request.host` on `.`, and looks up the first label against the `vessels` table.
With Familiars now sharing the same flat `<slug>.kotodamaapp.com` pattern (§1.1, revised), the
first label is a Familiar's slug just as often as it's a Vessel's — there is no longer a namespace
marker (like the earlier `.familiars.` label) to distinguish them by host shape alone. Two
requests with the same-shaped host must be told apart by **which registry has the row**, not by
host structure.

**PROPOSED for 6.5.5**: after `resolve_tenant()` finds no matching Vessel (`g.tenant` is still
`None`), the Familiar blueprint's own routing does a second lookup — by the same first label —
against the `familiars` table. If found, serve the Familiar; if neither table has the slug, 404.
Because the slug-collision check (§1.1) guarantees a slug can never exist in both tables at once,
this two-step lookup is unambiguous: a given host resolves to exactly one of "Vessel," "Familiar,"
or "neither," never both.

```python
# Illustrative — exact placement/wiring decided in 6.5.5
if g.tenant is None:
    slug = request.host.split(':')[0].split('.')[0]
    familiar = fetch_one("SELECT * FROM familiars WHERE slug = ?", (slug,))
    if familiar:
        # route to the Familiar blueprint's static-serving logic
        ...
```

This keeps `resolve_tenant()` itself untouched (still Vessel-only, as it is today) and adds
Familiar resolution as its own explicit second step, rather than teaching the Vessel-resolution
function about a concept it shouldn't need to know exists (AI_LAWS Law 10 in spirit — Familiar
logic doesn't bleed into Vessel-resolution code, even though both now live in the same subdomain
shape).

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

### 1.7 Custom domains (LOCKED 2026-08-26, added retroactively)

Added after a user question: "I want to host a static site with a proper subdomain, and point my
own registered domain (e.g. `www.masterkoldo.com`) at it." Vessels already had this — a
`custom_domain` column checked in `resolve_tenant()` (`WHERE vessel_slug = ? OR custom_domain =
?`) — but Familiars, the better conceptual fit for "small static site, no CMS," did not.

- `familiars.custom_domain` (nullable TEXT, §3) — optional, set at Summon time or anytime after
  via the Edit dialog. A Familiar with none set is unaffected and keeps resolving only at its own
  `<slug>.<BASE_DOMAIN>` subdomain.
- **Exact Host-header match only** — deliberately mirrors Vessels' existing behavior rather than
  being "smarter." `www.masterkoldo.com` and the bare apex `masterkoldo.com` are two distinct
  values; storing one does not make the other resolve. If both are wanted, that's either two
  Familiars' worth of custom_domain slots (not useful — a slug can only belong to one Familiar) or,
  more practically, a plain DNS/registrar-level redirect from the apex to `www`, outside Kotodama
  entirely.
- **Cross-table uniqueness enforced** (`is_custom_domain_available()` in `familiar_service.py`,
  mirrors `is_slug_available()`'s §1.1 reasoning exactly): a domain already set on a Vessel is
  rejected for a Familiar, and vice versa — checked at both `create_familiar()` and
  `update_familiar_custom_domain()`. SQLite can't express a UNIQUE constraint spanning two
  separate tables, same reasoning as `slug`, so this lives in application code.
  - **Known gap, documented rather than silently fixed**: Vessels' own `custom_domain` was never
    itself uniqueness-checked anywhere in `tenant_service.py`, before or after this addition. This
    means a pre-existing Vessel *could* already collide with a domain a new Familiar tries to
    claim — the check above stops the collision from being created going forward but can't
    retroactively catch one that already exists. Worth a small follow-up in `tenant_service.py`
    if this ever actually bites.
- Resolution: `resolve_and_serve_familiar()` (§1.3) now calls a new `get_familiar_by_host(host)`
  instead of slug-only lookup — `WHERE slug = ? OR custom_domain = ?`, same shape as
  `resolve_tenant()`'s own Vessel query. Every other caller in the codebase (admin edit/upload/
  delete routes) still uses slug-only `get_familiar_by_slug()` — a URL path parameter is never a
  full Host header, so that distinction matters.
- `is_custom_domain_available()` and `get_familiar_by_host()` both live in
  `shared_backend/services/familiar_domain_service.py`, not `familiar_service.py` — split out the
  same day, after the two functions pushed `familiar_service.py` over AI_LAWS Law 2's 400-line
  cap (448 lines). `get_familiar_by_slug()` and everything else stayed in `familiar_service.py`.
- **Getting a domain to actually resolve still requires the same two external steps §2.1 already
  documents for reaching production at all**: (1) DNS at the registrar pointing the domain at
  Render (a `CNAME` for `www`, an `A`/ALIAS record for the apex), and (2) adding that domain as
  its own **Custom Domain** entry on the Kotodama Render service (Render supports multiple domains
  per service — see `DEPLOY.md` Step 5). Saving `custom_domain` in the Familiars registry only
  controls which Familiar Kotodama serves once a request already arrives with that Host header —
  it does not by itself make DNS or TLS work.

### 1.8 Hidden files are never served (LOCKED 2026-12-01)

A git-backed Familiar's folder is a clone, so it contains `.git/`. Until 2026-12-01 the server
returned any file in the folder, including `.git/config`, to any visitor.

- A request is a 404 if any path segment starts with `.` (`.git`, `.env`, `.github`).
- The symlink-resolved target is checked too: a link to a hidden file, or to anything outside
  the Familiar's folder, is a 404.
- Enforced by `_is_private_path()` in `vessel_engine/familiars_bp.py`; covered by
  `TestHiddenFilesAreNotServed` in `tests/test_familiar_security.py`.
- Every other file in the folder is public, including docs and tests in an imported repo. Keep
  nothing private in a Familiar's repo outside hidden paths.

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

### 2.1 — Getting a Familiar's files to production (LOCKED 2026-07-28, added retroactively)

The rest of this section describes the local/dev picture. **Missed until Caelorum's actual
production launch**: because a Familiar's contents are gitignored from Kotodama's own repo by
design (above), there was — for the entire time this spec existed — no mechanism whatsoever for a
Familiar's files to reach the production server. A Familiar created locally only ever existed on
the machine that created it; the production platform DB and persistent disk had no record of it
and no copy of its files. This is now fixed, and the fix is part of the spec, not a one-off:

- `familiars.git_remote_url` (nullable) — a Familiar may optionally point at its own external git
  remote (e.g. `https://github.com/you/your-familiar.git`). Set via the Scrying Pool's "Import from
  Git URL" field on Summon, alongside `project_name`/`familiar_name` — when set,
  `create_familiar()` skips the blank local scaffold entirely (no placeholder `index.html`, no
  local `git init`) since the folder will be populated by a clone instead.
- `shared_backend/services/familiar_sync_service.py` clones (first time) or fetches +
  `reset --hard` + `clean -fd` (every time after) that remote's default branch onto
  `FAMILIARS_DIR/<slug>` — the production folder is meant to be an exact mirror of the remote, not
  a working copy with local drift.
- Two ways this runs: automatically, every boot, via `start.sh` calling
  `sync_all_familiars_from_git()` (never raises — one Familiar's sync failure is logged and
  skipped, every other Familiar and the app's own startup continue); or on demand, via the "⟳ Sync
  from Git" admin button, for when you don't want to wait for a full redeploy.
- **Render-specific requirement**: `render.yaml` must set `FAMILIARS_DIR`/`FAMILIAR_AVATAR_DIR` to
  paths on the persistent disk (`/var/data/...`) — same reasoning as `INSTANCES_DIR` for Vessels.
  Without this, a Familiar's folder defaults to a relative path inside the ephemeral build
  container and is wiped on every deploy.
- **Private-repo gotcha, confirmed live**: cloning a private Familiar repo requires that repo be
  explicitly added to the `GITHUB_TOKEN` fine-grained PAT's repository access list (Contents:
  Read-only is enough) — the same PAT already used for the three vessel submodules in
  `render.yaml`'s `buildCommand`. Those three never actually exercised the token because they're
  public; a private Familiar repo is likely the first real test of its scope. The failure mode
  looks like `remote: Write access to repository not granted` / `403` — misleading wording, it
  really means "this repo isn't in the token's list at all," not a literal write-permission gap.
- A Familiar with no `git_remote_url` (the original, still-supported path) is entirely unaffected
  — it just never gets swept into the sync loop.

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
| `git_remote_url` | TEXT, nullable | optional (§2.1) — external git remote a Familiar syncs from |
| `custom_domain` | TEXT, nullable | optional (§1.7) — exact Host-header match, cross-table unique with `vessels.custom_domain` |
| `status` | TEXT | `'active'` \| `'suspended'` (6.5.7b) |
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

**Vendor shortlist — researched 2026-07-23 (web search), still needs a final pick before 6.5.3 is
implemented.** A grep of the repo found no existing image-generation integration to reuse, and the
project owner asked for free options specifically. Flagging up front: I have not personally
verified any of these providers' current Terms of Service, uptime guarantees, or whether
"unlimited/always free" marketing claims hold up in practice — that's worth a quick look at each
provider's own docs before committing, not just secondary-source summaries.

| Option | Cost | Integration effort | Caveats |
|---|---|---|---|
| **Pollinations.ai** | Free, no account, no API key — image generation via a plain HTTP GET with the prompt in the URL (`https://image.pollinations.ai/prompt/<encoded-prompt>`) | Lowest — one HTTP call, no auth/credentials to manage in `.env` at all | Keyless public service: no SLA, no support contract, quality/uptime can vary since it's not a paid product. Reasonable for a personal-hosting project; worth a fallback path if a call fails (already required anyway, §4.2 below) |
| **Hugging Face free Serverless Inference API** | Free tier, rate-limited to roughly a few hundred requests/hour (HF doesn't publish an exact number) | Low-medium — needs a free HF account + API token in `.env` | Backed by an established platform, somewhat more institutional trust than a keyless service; cold starts on less-popular models; rate limit isn't guaranteed/contractual on the free tier |
| **Google Gemini/Imagen free tier (AI Studio)** | Free tier reported to exist for image models, exact current limits not independently confirmed by me | Medium — Google Cloud/AI Studio account + API key | I found this mentioned in a 2026 aggregator article but did not verify current terms directly against Google's own pricing page — treat as unconfirmed until checked |

**Recommendation**: start with Pollinations.ai for 6.5.3 — simplest possible integration (no
credentials at all), zero cost, and the required graceful-fallback-to-placeholder behavior already
covers its main weakness (no uptime guarantee). Keep Hugging Face as the documented fallback if
Pollinations turns out unreliable once real Familiars are being created. This is a recommendation,
not yet a locked decision — confirm before writing 6.5.3.

- **API key handling**: Pollinations needs none. If Hugging Face is used instead (or as fallback),
  store its token in `.env` as `FAMILIAR_AVATAR_HF_TOKEN`, following the existing
  `get_vessel_api_key()` fallback-lookup pattern in `shared_backend/services/tenant_service.py`
  for consistency, even though this key is platform-wide rather than per-vessel.
- **Prompt template (PROPOSED draft, to be refined against actual output)**:
  > "A single [creature/animal] rendered as a clean vector-style illustration, muted earthy
  > palette, subtle occult/mystical linework accents, centered on a plain background, no text, no
  > cartoon proportions, no kawaii/chibi style — tone should read as a tasteful familiar-spirit
  > companion illustration, not a children's character."

  The bracketed `[creature/animal]` slot is filled from a small curated species list (raven,
  black cat, toad, moth, owl, fox, etc.) chosen at generation time, same combinatorial spirit as
  the name generator. The rest of the prompt is fixed across every Familiar — that fixed remainder
  is what enforces visual consistency; do not vary it per-Familiar.
- **Storage**: `avatar_asset_path` points **outside** the Familiar's own git repo — convention
  `static/familiar_avatars/<slug>.png` (repo-root `static/`, servable via Flask's default
  `static` endpoint). **Correction, 2026-07-23**: the first draft of this doc proposed
  `kotodama_admin/static/familiar_avatars/`, which would have hit the exact same silent-404 bug
  already documented for vessel CSS in `SESSION_STATE.md`'s 6.3a entry —
  `Flask(__name__, template_folder='templates')` never sets `static_folder`, so only the
  repo-root `static/` directory is served by the built-in `static` endpoint; `kotodama_admin/`
  has no `static/` folder at all today. Verified by listing the repo before writing 6.5.3's code,
  not assumed. Reasoning for storing it Kotodama-side at all (rather than inside the Familiar's
  own repo) still holds: the avatar is Scrying Pool UI chrome (shown in the sidebar/menu card),
  not part of the hosted webapp itself. Storing it Kotodama-side also means the avatar (and the
  Familiar's name/card) keep rendering correctly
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

1. **Image-generation vendor + API key** (§4.2) — see decision log below, 2026-07-23.
2. ~~Production DNS wildcard for `*.familiars.<base-domain>`~~ — **resolved 2026-07-23**: no
   longer needed. §1.1 was revised to drop the dedicated sub-namespace; Familiars now reuse the
   `*.kotodamaapp.com` wildcard that already serves Vessels. No new DNS/Render action required.
3. **Exact file-extension allowlist** (§1.5) — drafted above, not yet reviewed against real
   Familiar use cases.
4. **Occult-register name fragments and creature-species list content** (§4.1, §4.2) — format is
   fixed here; the actual curated word/species lists are 6.5.2/6.5.3's own work.
5. **NEW (2026-07-23) — slug uniqueness across `vessels` and `familiars`** (§1.1) — a Familiar
   slug and a Vessel slug now share one flat namespace and must never collide; the cross-table
   uniqueness check needs to be added in 6.5.1/6.5.4 and doesn't exist yet.

### Decision log

- **2026-08-26** — per-Familiar custom domains added (§1.7), after a user question about
  pointing their own registered domain at a Familiar-hosted static site. Three design calls
  confirmed with the user before building (settable both at Summon and via post-creation Edit;
  exact Host-header match, no www/apex normalization, matching Vessels' existing behavior;
  cross-table uniqueness against `vessels.custom_domain` too) rather than picked unilaterally and
  flagged after the fact.
- **2026-07-28** — §1.2/§1.3's cookie-isolation guarantee now has an automated regression test
  (`tests/test_familiar_security.py::TestCookieIsolation::test_session_cookie_has_no_domain_scope`),
  closing the exact gap this document flagged in 6.5.0/6.5.13: "protected by the 6.5.13
  regression test, not by subdomain structure" — that test now exists and passes. All six 6.5.10
  pentest checks are automated the same way (17 pytest cases, commit `9f855a0`); see
  MASTER_PLAN.md 6.5.10 for the full breakdown of what's covered vs. still manual.
  Also found and fixed in the same pass: the dev-mode subdomain convention this document
  describes (`<slug>.localhost`, §1.1) is missing Kotodama's `:5004` port, so it never actually
  resolves to the running server on its own — every dev-mode link to a Familiar (the Scrying
  Pool's "Visit" button, or typing the subdomain by hand) needs the port appended, e.g.
  `caelorum-tarot-reading.lvh.me:5004`, not `caelorum-tarot-reading.localhost`. The Visit button
  itself is fixed (routed through the existing `manifest_vessel_url()` helper); this note is here
  so nobody hand-types the bare `.localhost` form again and gets a confusing 404 from an
  unrelated service on port 80.
- **2026-07-23** — subdomain scheme changed from a dedicated `familiars.` sub-namespace to the
  same flat pattern Vessels use (`<slug>.kotodamaapp.com`). Reason: no meaningful extra security
  (see corrected reasoning in §1.1) and the project owner doesn't have, and doesn't want to add, a
  second-level DNS wildcard in Render.
- **2026-07-23** — image-generation vendor: researched free options (§4.2), presented to project
  owner. Proceeded with the recommended default, **Pollinations.ai**, when told to continue
  through the remaining microsteps without stopping at each one — not an explicit "yes, use
  this one" from the project owner, worth flagging as a call made under that instruction rather
  than a directly confirmed pick. The provider call is isolated in one function
  (`_fetch_generated_image()` in `vessel_engine/familiars/avatar.py`), so swapping to Hugging
  Face or another provider later is a small, contained change if this turns out wrong.

---

*Written 2026-07-23, as MASTER_PLAN.md microstep 6.5.0. Security findings in §1.2–1.3 verified by
reading `app.py` in full and grepping the repository; not carried forward from assumption.*
