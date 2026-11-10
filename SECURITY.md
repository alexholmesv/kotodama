# SECURITY.md — Kotodama Security Standard

**Why this file exists (2026-10-29):** written when planning `backstagezilla`
(Improvazilla theatre's vessel), the first new vessel since BigYes going into real
production use by an actual troupe. Security needs to be designed in from the start
for it, not patched on afterward — and the engine it shares with every vessel needed
a written, enforceable standard rather than scattered tribal knowledge. This file is
that standard: what's already true and must stay true, what every new vessel must
satisfy before launch, and what's tracked as a known gap.

**Out of scope, by design:** payment/card processing. Kotodama's `Wealth Tapestry`
ledger is an *operational* record (who owes what, manifestations/sacrifices) — it
never stores raw card data and never will. Real payment processing routes through a
dedicated third party (Stripe or similar) when that's built; this file does not
cover PCI compliance because the platform is deliberately never in PCI scope.

---

## 1. What's already true (verified 2026-10-29, read the actual code — not assumed)

- **Tenant isolation is physical, not row-level.** Every vessel has its own SQLite
  file (`instances/<slug>/<slug>.db`), not a shared table with a `tenant_id` column.
  A missing `WHERE` clause can't leak another vessel's rows — there's no shared
  table to leak from. `g.tenant` is populated once per request in `app.py`'s
  `resolve_tenant()`, strictly from a parameterized `SELECT ... WHERE vessel_slug = ?
  OR custom_domain = ?` lookup against the Host header — so `tenant['vessel_slug']`
  is always a value that already exists as an active vessel row, never raw
  unvalidated request input.
- **Passwords are bcrypt-hashed everywhere** (`bcrypt.hashpw`/`checkpw`, cost factor
  12). No plaintext, md5, or sha1 found anywhere in the codebase.
- **Per-vessel secrets (Runes) are encrypted at rest** via Fernet
  (`shared_backend/auth/crypto.py`), keyed by `KOTODAMA_SECRET_RUNES`. That function
  already fails loudly (`RuntimeError`) if the key is unset — the right pattern,
  now also applied to `SECRET_KEY` (see §3 below).
- **KamiSama (platform admin) access is session + DB-role gated**
  (`shared_backend/auth/permissions.py::require_kamisama`) — it re-checks the
  person's role against the `persons` table on every request, not just a session
  flag.
- **Baseline security headers are applied to every response**
  (`app.py::apply_security_headers`): `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, and HSTS in production.
- **SQL is parameterized everywhere** (`AI_LAWS.md` already mandates this — verified
  spot-checks found no string-interpolated values in queries; table/column *names*
  are occasionally built from internal config like the vessel's `schema_prefix`, but
  that value always comes from the vessels table, never from request input).
- **Login-type endpoints are rate-limited**: `flask_limiter.Limiter` is wired in
  `extensions.py`/`app.py`, with explicit `@limiter.limit(...)` on vessel login,
  forgot-password, reset-password (`vessel_engine/routes/auth.py`), and the
  Scrying Pool admin login (`kotodama_admin/routes.py`).

## 1a. Production isolation — verified against the live Render dashboard (2026-10-29)

Raised as a concern: was production actually using a shared Postgres database for
every tenant (which would contradict §1's physical-isolation claim)? Checked the
live Render dashboard directly (not just the repo's config files) — the account has
exactly one resource total, the `kotodama` web service, no Postgres instance
anywhere. The 1GB persistent disk matches `render.yaml` exactly, with daily
automatic snapshots retained 7 days. Production genuinely uses the same per-vessel
SQLite-file isolation described in §1 above, on that persistent disk.

## 1b. Dev-only test login (added 2026-11-09)

`GET /dev-login?email=zz-qa-...&next=/path` (`vessel_engine/routes/dev_login.py`) signs in a **tagged QA
account without a password**, so browser checks can drive teacher / student / owner screens. It answers 404 unless
**all** of these hold: env `KOTODAMA_DEV_LOGIN=1`; the request host is `localhost` or ends in `.localhost`; the client
address is loopback; the email starts with `zz-qa-` and has an identity on this vessel. Real accounts can never be
signed in through it. Gate covered by `tests/test_dev_login.py`.

- Production must never set `KOTODAMA_DEV_LOGIN` (it is not in `render.yaml`; keep it that way).
- QA accounts are created and removed by `python scripts/qa_accounts.py create|cleanup`; cleanup deletes only
  `zz-qa-` rows and `ZZ QA` challenges, by ID. Never leave QA accounts in a database that goes to production.

## 2. Known gaps (tracked, not yet fixed — see MASTER_PLAN.md Phase 13)

- **No CSRF protection anywhere in current code.** `flask_wtf.CSRFProtect` is never
  instantiated. (Oddly, some of dojodesk's *old* templates still have a stray
  `csrf_token()` call left over from somewhere — not a working implementation,
  just a leftover.) Every state-changing form in BigYes and the Scrying Pool is
  currently exposed to classic cross-site form-POST CSRF. This is the single
  biggest gap in this file and should be closed before backstagezilla or any new
  vessel goes live with real users.
- **Rate-limit storage is `memory://`**, and `gunicorn.conf.py` runs 2 worker
  processes — each worker tracks its own counter, so the real-world limit is looser
  than the configured number, and resets on every worker restart/deploy. Needs a
  shared backend (Redis) to be correct under multiple workers. Not fixed here —
  provisioning Redis on Render is an infra/cost decision, not a code-only fix.
- **`psycopg2-binary` is a listed dependency that nothing in the codebase actually
  uses** (grepped — zero references outside `venv/`'s own vendored sqlalchemy). Not
  a vulnerability by itself, but every unused dependency is unreviewed attack
  surface and dead weight on the supply chain. Worth removing or explaining why
  it's kept, next time `requirements.txt` is touched.

## 3. Fixed this session (2026-10-29)

- **`SECRET_KEY` used to silently fall back to a hardcoded, publicly-known string**
  (`'dev_secret_change_me_before_use'`) if the env var was unset. Since Flask signs
  session cookies with this key, that default would let anyone forge a valid
  session — including one claiming to be KamiSama, since `require_kamisama` trusts
  `session['person_id']` and looks it up, with no further check that the cookie
  itself is genuine. **Fixed in `app.py`**: now raises `RuntimeError` at startup if
  `SECRET_KEY` is unset AND `ENV=production`, matching the existing
  `KOTODAMA_SECRET_RUNES` fail-fast pattern. Local/dev keeps the convenience
  default so `flask run` still works unconfigured.
- **`database.py::get_tenant_db(slug)` built a filesystem path
  (`instances/<slug>/<slug>.db`) with zero validation of its own.** In practice
  every current caller passes a slug already validated by `resolve_tenant()`'s
  DB lookup, so this wasn't exploitable through the normal request path today —
  but the function's own safety depended entirely on every future caller staying
  disciplined about that, which is a fragile invariant for something that builds a
  path. A slug containing `..` could otherwise escape `instances/` entirely (path
  traversal / cross-tenant DB access from a single typo in a future route). Added
  a slug-format validator (`^[a-z0-9][a-z0-9_-]{0,63}$`) directly in the function,
  so the guarantee is structural instead of conventional. Verified against every
  current vessel slug (bigyes, dojodesk, rayfitness, testgym) — all pass.
- Full test suite re-run after both fixes: 145 passed, same 5 pre-existing
  unrelated errors (see SESSION_STATE.md) — no regression.

## 4. Pre-launch checklist — every new vessel, backstagezilla included

Before a vessel goes live for real end users (not a dev/demo instance):

- [ ] `SECRET_KEY` and `KOTODAMA_SECRET_RUNES` are set in the real production
      environment (Render), not left to fall back to any default.
- [ ] The vessel's own Resend API key (or SMTP config) is entered in its Runes —
      verify via a real test send (password reset to a real inbox), not assumed.
- [ ] `ADMIN_SECRET_PATH` is a real random value, not the `admin` default.
- [ ] Confirm the vessel's `.db` file lives on persistent storage on Render (not
      ephemeral disk that resets on redeploy) — this is a data-loss risk as much as
      a security one.
- [ ] Any per-vessel PII fields (member emails, phone numbers, addresses) are only
      ever shown to roles that need them — spot-check the relevant templates/routes
      for an access-control gate, don't assume one exists.
- [ ] If the vessel handles money in any form (dues, ticket sales, donations) and
      it's not going through a real payment processor yet, confirm explicitly with
      the client that no card data is being collected or stored anywhere in Kotodama
      — per this file's scope note above.
- [ ] `KOTODAMA_DEV_LOGIN` is NOT set in production, and no `zz-qa-` accounts exist in the live database
      (`python scripts/qa_accounts.py cleanup` on a copy first if unsure).
- [ ] Run the full test suite against a snapshot before the vessel's first real
      production deploy (see `KOTODAMA_CRITICAL_RULES.md` for the no-network-in-
      `device_bash` workaround).

## 5. For whoever (human or AI) touches this file next

This is a living document — when a new gap is found or closed, update §2/§3 here,
not just in SESSION_STATE.md (that file rotates out of context; this one is read
every security-relevant session). If you fix something here, re-run the test suite
and say so in the same entry.
