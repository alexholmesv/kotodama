================================================================================
PROJECT ARCHITECTURE BLUEPRINT: KOTODAMA (言霊) — SYSTEMIC SUPREMACY EDITION
================================================================================

PROJECT METADATA:
- Name: Kotodama (言霊)
- Framework: Flask 3.x (Python-based Micro-framework)
- Port: 5004 (local development) — NEVER change this
- Python: 3.11.x
- Database: SQLite (Development & Local Isolation) / PostgreSQL (Production Core via Render)
- CSS & UI Layer: Tailwind CSS (Utility-first frontend builds per vessel instance)
- Communication Services: Resend API (Transactional Email, Welcome sequences, System notifications)
- Deployment: Render.com with Gunicorn
- Auth: Session-based with bcrypt password hashing
- Frontend: Each vessel has COMPLETELY SEPARATE CSS/JS/LAYOUTS
- Design Philosophy: Magickal / Occult / Tarot / Mystical aesthetic for the Scrying Pool; clients get THEIR own design

## The Sacred Vernacular (Core Domain Glossary)

This glossary defines the canonical naming layer for all Kotodama domain concepts.
Use these terms in all documentation, UI copy, and internal discourse.

| Mundane Term              | Sacred Vernacular              | Notes                                                                 |
|---------------------------|-------------------------------|-----------------------------------------------------------------------|
| Tenant / Client Instance  | **Vessel**                    | An isolated, self-contained instance summoned by KamiSama             |
| Configuration Settings    | **Runes**                     | Encrypted per-vessel parameters; inscribed via the "Inscribe Runes" panel |
| Business Type             | **Elemental Affinity**        | The archetypal nature of a vessel's practice (see affinities below)   |
| Pricing Plan / Plan Tier  | **Arcana Tier**               | Minor Arcana (single-view) or Major Arcana (multi-role matrix)        |
| Admin Dashboard           | **The Scrying Pool**          | KamiSama's private control panel; entirely invisible to vessel users  |
| Financial Ledger          | **The Wealth Tapestry**       | Isolated per-vessel ledger weaving together Manifestations & Sacrifices |
| Revenue / Income Entry    | **Manifestation**             | A Wealth Tapestry entry of type `revenue`                             |
| Expense / Cost Entry      | **Sacrifice**                 | A Wealth Tapestry entry of type `expense`                             |

**Elemental Affinities (Business Types):**
- **Air / Mind** — Schools, academies, performing arts studios (archetype: `school`)
- **Earth / Body** — Dojos, gyms, martial arts and movement practices (archetypes: `dojo`, `gym`)
- **Fire / Will** — Retailers, product-driven commerce, inventory operations (archetype: `retailer`)
- **Water / Flow** — Production companies, creative studios, contract-driven workflows (archetype: `producer`)

**Arcana Tiers (Plan Levels):**
- **Minor Arcana** — Single unified dashboard; `use_multirole_views = False`
- **Major Arcana** — Full multi-role matrix; `use_multirole_views = True`; unlocked via the Inscribe Runes panel

================================================================================

CORE ARCHITECTURE PRINCIPLES:
1. Clients NEVER see Kotodama — they see THEIR app on THEIR subdomain with THEIR design.
2. Each vessel has COMPLETELY SEPARATE frontend setups (CSS, JS, layouts, templates).
3. Shared functionality handles backend services, database pooling, and core auth, but NEVER shared frontend components.
4. The Scrying Pool is YOUR private command mirror — invisible to all vessel users.
5. When summoning a new vessel, you provide a "seed design" — Claude Design then evolves it independently.
6. Each vessel's design lives in its own directory, never shared or inherited after creation.
7. Upon adding a new feature to the engine, KamiSama must be able to view it in the Scrying Pool's feature library.
8. Each vessel's Runes must be able to easily activate/deactivate (cast/dispel) particular functionalities EXCEPT for core functionalities.
9. By default all functionalities are on.

VESSEL ISOLATION VIA GIT SUBMODULES:
- **Airlocked Repositories**: To allow cosmetic and template updates to a single vessel in production without forcing a full Git redeployment or server restart of the entire Kotodama engine, the `instances/` directory acts as a container for detached Git Submodules.
- **Main Engine Cleanliness**: The main Kotodama Git repository tracks the core codebase, the Scrying Pool, backend engines, and `templates_forge/`. It ignores individual vessel directory updates, keeping tracking footprints completely pristine.
- **Automated Provisioning Workflow**: When a new vessel is summoned, the onboarding automation script (`scripts/provision_new_instance.py`) must clone the targeted archetype from `templates_forge/`, initialize a brand-new Git repository inside that vessel's folder, link it to a newly generated private remote GitHub repository for that specific client, and register it as a submodule within the parent ecosystem.

VESSEL BACKUP & RESTORE ENGINE (Safe Snapshot & Recovery Workflows):
- **Quick Backup**: One-click 7z compression of `instances/[slug]/*` (excludes .git submodule metadata).
  * Stored in `backups/[slug]/` with timestamp: `{slug}_{YYYYMMDD_HHMMSS}.7z`
  * Useful before redeployment, risky template updates, or as a recovery checkpoint.
  * Accessible via Scrying Pool: GET/POST `/vessels/<slug>/backup`
- **Quick Restore**: Decompress a 7z backup over the current instance folder.
  * Preserves .git submodule state (does not overwrite tracked metadata).
  * Available via Scrying Pool: GET/POST `/vessels/<slug>/restore`
  * Use when recovering from a broken deployment or reverting to a known-good state.
- **Clean Redeploy**: Full vessel reset with automatic backup.
  * Step 1: Creates a pre-redeploy backup (auto-saved).
  * Step 2: Cleans `instances/[slug]/*` (preserves .git).
  * Step 3: Reprovisions from archetype template.
  * Available via Scrying Pool: GET/POST `/vessels/<slug>/redeploy`
  * Solves the "instance folder already exists" blocker that prevented redeployment.
- **Implementation**: Module `vessel_backup_restore.py` with functions:
  * `backup_vessel(project_root, slug)` — creates 7z snapshot
  * `restore_vessel(project_root, slug, backup_filename, skip_git=True)` — extracts 7z
  * `clean_vessel(project_root, slug, preserve_git=True)` — safely removes instance files
  * `list_backups(project_root, slug)` — enumerates available backup files
- **Provision Script Update**: `scripts/provision_new_instance.py` now accepts `--force-clean` flag.
  * When `force_clean=True`, the script cleans the existing folder before reprovisioning.
  * Idempotent: safe to call repeatedly without manual file deletion.

CENTRALIZED KAMI-SAMA AUTHORITY & OWNER PROVISIONING:
- **Immutable Platform Authority**: Local vessel user management modules are strictly blocked from revoking, editing, or locking out any account flagged as **KamiSama** by the Kotodama core system.
- **Complete Shadow Isolation**: **KamiSama** accounts must be entirely excluded from vessel-facing databases, user tables, and administrative directories, rendering them completely invisible to standard vessel users.
- **System Masked Audit Trail**: Any state-changing actions or data modifications executed within a vessel by **KamiSama** must be intercepted and written to the local audit logs under the system actor identity `Kotodama Admin`.
- **Root Bootstrapping Lifecycle**: **KamiSama** serves as the foundational, omnipotent genesis identity for every new vessel, operating via global auth to provision the client's local owner accounts and configure their internal permission matrices from within the application context.
- Local vessels manage their own regular staff, student, client, and basic manager accounts locally within the boundaries of each individual vessel.

DYNAMIC ROLE-VIEW SCALING (ARCANA TIER EVOLUTION):
- **Arcana-Tier-Driven View Complexity**: Every vessel archetype is capable of running in either Minor Arcana (single-dashboard) or Major Arcana (multi-role matrix) mode. This configuration is governed dynamically by the `use_multirole_views` boolean Rune stored inside the vessel's encrypted Runes string (`config`).
- **On-The-Fly Tier Ascension**: To easily upgrade a vessel that started on Minor Arcana (e.g., a scaling school or studio ascending to Major Arcana), **KamiSama** can flip `use_multirole_views` to `True` at any point via the Inscribe Runes panel.
- **Runtime Layout Splitting**: When `use_multirole_views` evaluates to `True`, the vessel's base controllers immediately activate the multi-role layout matrix, dynamically serving specialized sub-dashboards and restricted view scopes based on the user's `identities.identity_type` (e.g., `teacher`, `stage_manager`, `student`, `member`).
- **Graceful Fallback**: If `use_multirole_views` is `False` (Minor Arcana), all active sub-dashboards are bypassed, routing all authorized local managers cleanly through a singular, unified administrative control panel.

UNIVERSAL WEALTH TAPESTRY ENGINE & KPI CORE:
Every archetype natively includes an isolated Wealth Tapestry table `{prefix}_financial_ledger` and an executive reporting interface. Access rule: Vessel Owners inherit unconditional finance rights regardless of their own `can_view_finances` flag. Non-owner staff require `can_view_finances == 1`. The self-referential lock (owner needing the flag before they can grant it) is resolved in `renderer.py` (context) and `auth.py` (`require_finance_access`).
- Basic Tracking: Manifestations vs. Sacrifices, Cash Flow Streams, and Client Lifetime Value (CLV).
- Advanced KPI Trackers: MRR/ARR for subscription vessels (Air/Mind schools, Earth/Body dojos and gyms); Inventory Turnover & Margin Protections for Fire/Will retail and Water/Flow production archetypes.
- Universal Lockout: Regardless of whether a vessel operates under Minor or Major Arcana, the Wealth Tapestry is completely airlocked from standard workers, instructors, or students.

ENVIRONMENT-AWARE DYNAMIC SUBDOMAIN ROUTING:
The `manifest_vessel_url(vessel_subdomain)` helper is registered as a Jinja2 context processor in `app.py`
and is available in all admin templates. It resolves a vessel's public URL based on the `ENV` environment
variable, avoiding hardcoded hostnames across dev and production environments.

URL Matrix:

| Environment      | ENV value     | Formula                                    | Example output                        |
|------------------|---------------|--------------------------------------------|---------------------------------------|
| Local dev        | `development` | `http://{slug}.lvh.me:{PORT}`              | `http://bigyes.lvh.me:5004`           |
| Production       | `production`  | `https://{slug}.{BASE_DOMAIN}`             | `https://bigyes.yourdomain.com`       |

- `{slug}` is extracted as the first segment of the stored `subdomain` value (e.g. `bigyes` from `bigyes.localhost`).
- `lvh.me` is a public wildcard DNS service that resolves any `*.lvh.me` to `127.0.0.1`, enabling true
  subdomain routing locally without editing `/etc/hosts`.
- In production, set `ENV=production` and `BASE_DOMAIN=yourdomain.com` in the environment.
- Port is sourced from the `PORT` env var (default `5004`); it is omitted in production URLs.

The helper is wired to all "Peer Through the Veil" action buttons in the Scrying Pool:
- `base_admin.html` (vessel registry table row)
- `vessel_detail.html` (vessel detail status bar)

Edge cases handled:
- Empty / null subdomain returns `#` (safe no-op link).
- Trailing slashes are not appended (Flask handles routing without them).
- Protocol is enforced (`http` in dev, `https` in prod); never mixed.

Configuration variables (`.env`):
- `ENV` — `development` (default) or `production`
- `BASE_DOMAIN` — production root domain (e.g. `yourdomain.com`); unused in dev
- `PORT` — local dev port (default `5004`)

FORTIFIED SECURITY ROUTINES:
1. AT-REST ENCRYPTION: Every payload written to `tenants.config` (the vessel's Runes) is symmetrically encrypted using AES-256 (Fernet). Key (`KOTODAMA_SECRET_RUNES`) resides purely in environment variables.
2. HIDDEN SCRYING PATH: The Scrying Pool path is decoupled from `/admin` and mapped dynamically via environment variable (`ADMIN_SECRET_PATH`).
3. AIRTIGHT ISOLATION: Multi-vessel middleware flushes and rebuilds `g.tenant` on every request. Direct parameterized positional arrays exclusively prevent SQL injection vectors.

COMPLETE DIRECTORY STRUCTURE:

kotodama/
├── app.py                          # Flask factory + Dynamic Hidden Scrying Pool Context Middleware
├── database.py                     # Vessel-aware parameterized query layer
├── db_init.py                      # Schema creation + seed data
├── vessel_backup_restore.py        # Backup/Restore/Clean engine (7z compression, recovery workflows)
├── requirements.txt                # ALL dependencies pinned
│
├── kotodama_admin/                 # YOUR private Scrying Pool (invisible to vessel clients)
│   ├── __init__.py
│   ├── routes.py                   # Vessels, Inscribe Runes, Backup/Restore, Redeploy, and KamiSama structural overrides
│   └── templates/
│       ├── base_admin.html         # Scrying Pool base (dark, mystical, tarot-themed)
│       ├── tenant_detail.html      # Vessel control mirror, "Inscribe Runes" form, and "Summon Owner" panel
│       ├── vessel_backup.html      # Quick Backup interface (create snapshots)
│       ├── vessel_restore.html     # Quick Restore interface (recover from backup)
│       ├── vessel_redeploy.html    # Clean Redeploy interface (reset + reprovision)
│       └── templates_dashboard.html # View/Config/Edit active boilerplate blueprints and templates
│
├── templates_forge/                # COMPLETED BASELINE TEMPLATES (COPIED TO NEW VESSELS)
│   # All subdirectories below automatically include Wealth Tapestry wrappers, basic controls, and conditional multi-role splits
│   ├── base/                       # Pure universal Client CRUD + Wealth Tapestry + Owner Dashboard
│   ├── school/                     # Air/Mind — BigYes boilerplate layout + Class scheduling + Subscription MRR trackers (Supports conditional Major Arcana)
│   ├── dojo/                       # Earth/Body — DojoDesk blueprint + Belt system + Martial Arts MRR trackers (Supports conditional Major Arcana)
│   ├── gym/                        # Earth/Body — Gym setup + capacity UI modules + Recurring billing metrics
│   ├── retailer/                   # Fire/Will — Retail asset lists + inventory turnover & margin analysis panels
│   └── producer/                   # Water/Flow — Production workflow + contract value realization tracking
│
├── instances/                      # CONTAINER FOR ISOLATED VESSEL GIT SUBMODULES
│   ├── .gitkeep
│   ├── bigyes/                     # Active BigYes Theatre vessel (Air/Mind — managed as a trackable submodule repo)
│   ├── dojodesk/                   # Active DojoDesk vessel (Earth/Body — managed as a trackable submodule repo)
│   └── ... 
│
├── shared_backend/                 # SHARED FUNCTIONALITY ONLY (NO FRONTEND SHARING)
│   ├── auth/
│   │   ├── crypto.py               # Fernet AES-256 symmetrical Runes encryptor/decryptor
│   │   └── permissions.py          # KamiSama enforcement (Blocks local modifications to top-down overrides)
│   └── services/
│       ├── tenant_service.py       # Vessel provisioning via templates_forge selection, Runes injection
│       └── superuser_service.py    # Master context management handled by KamiSama
│
└── tests/
    ├── test_tenant_isolation.py  
    ├── test_financials.py          # Verifies cross-vessel Wealth Tapestry lockouts and evaluates KPI calculations accuracy
    └── test_superuser_privileges.py # Validates that local vessels cannot mutate or delete KamiSama records

DATABASE SCHEMA (db_init.py):
-- Note: table names use conventional identifiers; domain names follow the Sacred Vernacular above.
-- `tenants` = Vessels | `config` = Runes | `business_type` = Elemental Affinity | `financial_ledger` = Wealth Tapestry

CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    subdomain TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    business_type TEXT NOT NULL,   -- Elemental Affinity: 'school' (Air/Mind), 'dojo'/'gym' (Earth/Body), 'retailer' (Fire/Will), 'producer' (Water/Flow)
    schema_prefix TEXT NOT NULL,
    instance_path TEXT NOT NULL,
    custom_domain TEXT,         
    config TEXT,                   -- Runes: AES-256 encrypted JSON storing Arcana Tier flags (use_multirole_views) and enabled core features
    suspension_reason TEXT,
    suspended_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Platform audit (Kotodama / Scrying Pool only)
CREATE TABLE platform_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    action TEXT NOT NULL,
    tenant_slug TEXT,
    details TEXT,
    ip_address TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Persons (users across all vessels)
CREATE TABLE persons (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('kotodama_admin', 'tenant_admin', 'tenant_user')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Identities (per-vessel user access)
CREATE TABLE identities (
    id TEXT PRIMARY KEY,
    person_id TEXT NOT NULL REFERENCES persons(id),
    tenant_slug TEXT NOT NULL,
    identity_type TEXT NOT NULL,   -- 'owner', 'manager', 'teacher', 'stage_manager', 'student', etc.
    can_view_finances INTEGER NOT NULL DEFAULT 0,
    is_owner INTEGER NOT NULL DEFAULT 0,
    department TEXT,
    points INTEGER DEFAULT 0,
    bio TEXT,
    avatar TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(person_id, tenant_slug, identity_type)
);

-- Dynamic instantiation script maps per-vessel:
-- CREATE TABLE {prefix}_clients (
--     id TEXT PRIMARY KEY,
--     full_name TEXT NOT NULL,
--     email TEXT,
--     phone TEXT,
--     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
-- );
--
-- Wealth Tapestry — per-vessel Manifestations (revenue) and Sacrifices (expenses):
-- CREATE TABLE {prefix}_financial_ledger (
--     id TEXT PRIMARY KEY,
--     entry_type TEXT NOT NULL CHECK (entry_type IN ('revenue', 'expense')),  -- 'revenue' = Manifestation, 'expense' = Sacrifice
--     category TEXT NOT NULL, -- 'subscription', 'one_time', 'inventory', 'overhead'
--     amount REAL NOT NULL,
--     client_id TEXT REFERENCES {prefix}_clients(id),
--     recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
-- );

EXTERNAL SERVICES INTEGRATIONS Matrix:
- Transactional Outbound Email: Resend API integration (Handles programmatic auth invites, Arcana Tier notifications, custom domain sender hooks).
- External Dynamic File Backup: Google Drive API v3 (For shipping automated `.7z` multi-vessel snapshot archives).
- Frontend Styling Compile Engine: Tailwind CSS CDN standalone engine (local development mode) and Tailwind CLI pipeline deployment automation scripts inside `instances/`.

INTEGRATION DEPENDENCIES (requirements.txt Core Pinned Scopes):
Flask==3.0.3                      # Core WSGI web engine framework
Jinja2==3.1.3                     # Server-side HTML template rendering logic
Werkzeug==3.0.1                   # WSGI utility handling security routers and contexts
psycopg2-binary==2.9.9            # Production PostgreSQL engine adapter for Render environments
bcrypt==4.1.3                     # Secure irreversible hashing parameters for local passwords
alembic==1.13.1                   # Structural database schema migration tools
gunicorn==21.2.0                  # Production WSGI HTTP server mapping
python-dotenv==1.0.1              # Environmental variable lookup engine parsing system configurations
cryptography==42.0.5              # AES-256 Fernet block package for at-rest Runes encryption
flask-limiter==3.5.0              # Advanced rate-throttling middleware for routing endpoints
py7zr==0.21.1                     # High-compression backup module packaging vessel states
resend==0.8.0                     # Official Resend Python SDK integration for programmatic transactional emails
google-api-python-client==2.128.0 # Remote storage communication engine handling automated pushes
google-auth-oauthlib==1.2.0       # Automated API authentication processing frameworks
requests==2.31.0                  # Standard HTTP client handling API verification webhooks

THE SCRYING POOL (YOUR PRIVATE COMMAND MIRROR):
- Terminology: "Templates Dashboard" -> "The Template Forge", "Freeze Vessel to Template" -> "Capture Echo", "App Config Editor" -> "Inscribe Runes"

Scrying Pool routes (kotodama_admin/routes.py routing controlled dynamically via environment strings):
- GET /<ADMIN_SECRET_PATH>/templates - Lists active template blueprints, file scopes, and structural defaults
- POST /<ADMIN_SECRET_PATH>/templates/<id>/edit - Updates view options or metadata configurations for a blueprint archetype
- POST /<ADMIN_SECRET_PATH>/vessels/capture - "Capture Echo" protocol takes an existing customized vessel slug and copies its exact configuration structure back into a fresh template folder within `templates_forge/` for later deployments.

BUILD ORDER (EXECUTE EXACTLY):
1. Foundation - Complete workspace layouts, setup files, pinning requirements
2. Database Layer - Parameterized abstraction adapters with core shared client schemas
3. Cryptography Engine - Symmetric Fernet wrappers securing Runes (vessel configs) at rest
4. Communications Module - Resend SDK interface utility implementation (`shared_backend/services/email_service.py`)
5. Template Forge Assembly - Constructing the underlying `templates_forge/` directory with standalone Tailwind configuration elements for all 6 core Elemental Affinity archetypes: Base, School (Air/Mind), Dojo (Earth/Body), Gym (Earth/Body), Retailer (Fire/Will), Producer (Water/Flow).
6. Routing Middleware Framework - Multi-vessel context extraction and hidden Scrying Pool pathway gatekeepers
7. Scrying Pool Portal - Execution modules including the Inscribe Runes panel (featuring the Arcana Tier toggle for Major/Minor ascension) and Template Forge workflow controls
8. Onboarding Automation - Scripting vessel summoning using dynamic blueprint cloning and automated Git Submodule workspace registrations (`scripts/provision_new_instance.py`)
9. Vessel Content Engines - Template render bindings handling Client CRUD out of the box per archetype, honoring the runtime Arcana Tier state of the multi-role views switch
10. Custom Extension Utilities - Implementation of `scripts/extract_to_template.py` to support "Capture Echo" conversions
11. Vessel Migrations - System importers handling processing pipelines for legacy data arrays
12. Security Hardening - Verification of bcrypt parameters, strict multi-gate banishment verifications, circuit limit thresholds
13. Validation Harness - Run testing libraries confirming archetype structural integrity, operational CRUD isolation, vessel backup rules, and Runes encryption safety blocks.
================================================================================

ROUTE EXPANSION LOG (2026-06-02 — Dead Link Resolution):
================================================================================

The following routes were added to vessel_engine/routes.py during a full dead-link
audit and resolution pass. All routes validated with py_compile + 50-test suite.

NEW PAGE ROUTES:
- GET /profile           — Current user profile page (email → _clients lookup)
- GET /settings          — Account settings page (new settings.html template)
- GET /privacy           — Privacy policy page (public, no auth required)
- GET /privacy-policy    — Legacy alias → redirect /privacy
- GET /privacy-policy.html — Legacy alias → redirect /privacy
- GET /profile/edit      — Legacy alias → redirect /settings
- GET /backstage/comms   — Communications blast page

NEW API ROUTES:
- POST /api/attendance             — JSON attendance mark (ensemble_room.html)
- GET  /api/inbox/messages         — Inbox messages (stub)
- POST /api/inbox/reply            — Inbox reply (stub)
- POST /api/comms/mark-read        — Mark inbox entry read (stub)
- GET  /api/comms/log/<log_id>     — Comms log detail (stub)
- POST /api/profile/forced-password-change — First-login forced PW (full impl)
- GET  /api/reports/seasonal-trends        — Reports panel (stub)
- GET  /api/reports/show-efficiency        — Reports panel (stub)
- GET  /api/reports/top-spenders           — Reports panel (DB query)
- GET  /api/reports/volunteer-metrics      — Reports panel (stub)
- POST /api/shift/claim            — Volunteer shift claim (assign_shift impl)
- POST /api/shift/drop             — Volunteer shift drop (assign_shift impl)
- POST /api/shift/respond          — Student accepts/declines an assigned shift (respond_shift impl; awards +20 pts on accept)
- GET  /api/shift/my-shifts        — Returns shifts assigned to the current student (requested + accepted)
- GET  /api/challenge/pending      — Challenge system (full impl: returns unresolved challenges per student with acceptance/response/rating status)
- POST /api/challenge/post         — Teacher posts a challenge (title, description, points)
- POST /api/challenge/accept       — Challenge system (full impl: student accepts, starts 30s response timer)
- POST /api/challenge/submit       — Challenge system (full impl: validate 30s window, save response, award trophies)
- POST /api/challenge/deploy       — Legacy deploy alias → now calls post_challenge()
- GET  /api/challenge/responses/<id> — Returns responses with favorite/rating counts
- POST /api/challenge/rate         — Favorite a response (one rating per person per challenge)
- POST /api/challenge/resolve/<id> — Auto-resolve winner by most favorites (48h maturity check)
- GET  /api/trophies               — Student's earned trophies
- GET  /api/trophies/all           — All trophy definitions with earned counts
- GET  /api/student/contacts       — Categorized list of messageable people (teachers + students, excludes self)
- POST /api/student/message/send   — Send message via inbox infrastructure
- GET  /api/student/messages/sent  — Outbox view
- POST /api/class/assign-teacher   — Updates instructor on _classes (full impl)
- POST /api/classes/unenroll       — Deletes enrollment row (full impl)
- GET  /api/class/<id>/finances    — Class-level financials (stub)
- POST /api/class/<id>/finances/fee — Class-level fee (stub, returns placeholder)
- POST /api/teacher/message        — Teacher messaging (stub)
- POST /api/terms/update           — Terms update (stub)
- GET/DELETE /api/spontaneity/pool/<id> — Pool item management (stub)
- GET  /api/privacy/export         — GDPR data export (full impl: account + enrollments + attendance)
- GET  /belt_system/history        — Full belt promotion history (limit 500)

ADMIN PANEL FIXES (kotodama_admin/routes.py):
- section='templates' → section='templates_forge'  (Template Forge nav active state)
- section='audit'     → section='audit_log'         (Audit Runes nav active state)

RENDERER FIX (vessel_engine/renderer.py):
- Added char_avatars=[] default (used by _user_config_modal.html)

TEMPLATE CONTEXT ENRICHMENTS:
- dashboard route: belt_counts (list), belt_total, news_posts for dojodesk
- clients() / client_new() / client_edit(): added all_m=all_clients for dojodesk
- backstage_callboard: added all_members=get_clients_as_users()
- backstage_scene_library: added items=[], categories=[], counts={}
- backstage_activity_log: entries=[], filter_name, filter_date_from/to from QS
- backstage_finances: class_balances, show_balances, filter_date_from/to
- backstage_shows: shows_with_cast_json (cast JOIN per show)
- classes route: all_students_json, all_teachers_json, total_enrolled, terms, terms_json (seeded via seed_default_terms on first load)
- profile route: shaped enrolled classes with teacher_name/initials/schedule

NEW FILE:
- instances/bigyes/templates/settings.html — Account settings page

================================================================================

LOCAL DEVELOPMENT VESSEL BASELINE STATE (as of 2026-06-01):
================================================================================

All mock and seed data has been purged from both active local development vessel
databases. All transactional ledgers start from zero. Admin and platform login
records are fully intact.

PLATFORM DATABASE (kotodama.db):
- Table `vessels`: 3 registered active vessels (bigyes, dojodesk, rayfitness)
- Table `persons`: 1 KamiSama admin — alex@kotodamaapp.com (role: kotodama_admin)
- Table `identities`: 0 rows (no vessel-scoped identity assignments yet)
- Table `platform_audit_log`: tracking begins at zero
- Table `wealth_tapestry`: tracking begins at zero

BIGYES THEATRE VESSEL (instances/bigyes/bigyes.db):
- Vessel slug: bigyes | Elemental Affinity: school (Air/Mind) | Arcana tier prefix: by
- Table `by_clients`:          0 rows — clean baseline
- Table `by_classes`:          0 rows — clean baseline
- Table `by_enrollments`:      0 rows — clean baseline
- Table `by_belt_promotions`:  0 rows — clean baseline
- Table `by_financial_ledger`: 0 rows — Wealth Tapestry tracking begins at zero
- Note: tables use UUID (TEXT) primary keys; no sqlite_sequence resets needed

DOJODESK VESSEL (instances/dojodesk/dojodesk.db):
- Vessel slug: dojodesk | Elemental Affinity: dojo (Earth/Body) | Arcana tier prefix: dd
- Table `dd_clients`:          0 rows — clean baseline
- Table `dd_classes`:          0 rows — clean baseline
- Table `dd_enrollments`:      0 rows — clean baseline
- Table `dd_belt_promotions`:  0 rows — clean baseline
- Table `dd_financial_ledger`: 0 rows — Wealth Tapestry tracking begins at zero
- Note: tables use UUID (TEXT) primary keys; no sqlite_sequence resets needed

RAYFITNESS VESSEL — FULL FEATURE BUILD (2026-06-03):
- Vessel slug: rayfitness | Elemental Affinity: gym (Earth/Body) | Subdomain: rayfitness.localhost
- Instance DB: instances/rayfitness/rayfitness.db — fully provisioned with rich seed data
- Instance templates: instances/rayfitness/templates/ — overrides gym archetype for all pages

SCHEMA ADDITIONS (rayfitness_* prefix, also added to db_init.py for future gym vessels):
  rayfitness_member_payments:  payment records per member (amount, sessions, method, period, status)
  rayfitness_classes:          + trainer_id (FK) + class_color columns
  rayfitness_clients:          + sessions_purchased, sessions_used, payment_status, next_payment_due, monthly_fee

SEED DATA (scripts/seed_rayfitness.py):
  4 trainers, 16 members, 7 weekly classes, 67 attendance records, 22 payment records, 39 ledger entries

NEW DB HELPERS (vessel_engine/db_helpers.py):
  get_member_payments()         — payment records with month/year/date/member/status filters
  create_member_payment()       — record payment + sync client sessions_purchased + payment_status
  mark_payment_status()         — flip status on a single payment record
  mark_member_payment_status()  — set payment_status flag on a member client
  get_payment_summary_kpi()     — paid/overdue/pending counts + collected/outstanding totals
  get_clients_with_payment_info()— members enriched with trainer name, last payment, sessions remaining
  get_weekly_calendar()         — 7-element week_days list with classes embedded per day
  get_attendance_for_class()    — attendance records for a specific class
  get_attendance_stats()        — today/this_week/this_month/total check-in counts
  get_enrolled_members_for_class()— active enrolled members for quick class check-in

NEW ROUTES (vessel_engine/routes.py):
  GET  /financials?tab=overview|payments|ledger&month&year&date_from&date_to
  POST /financials/payment/new           — record member payment
  POST /financials/payment/<id>/mark     — flip payment record status
  POST /financials/member/<id>/mark      — quick mark member paid/overdue
  POST /api/financials/message-unpaid    — send reminder to all overdue/pending members (Resend)

TEMPLATE CHANGES (instances/rayfitness/templates/ + templates_forge/gym/templates/):
  dashboard.html   — weekly 7-column calendar grid; "View Month" toggle (JS calendar); payment + attendance KPI strip
  financials.html  — 3-tab layout (Overview / Member Payments / Ledger); date filters; member payment tracker
                     with Mark Paid/Overdue per-member; Record Payment form; Message Unpaid modal (email blast)
  students.html    — CSV bulk upload (POST /api/person/bulk-upload); payment status/sessions/last payment columns;
                     payment status filter dropdown; Next Due column; Reactivate button
  attendance.html  — Quick Class Check-in panel: class selector + enrolled member checkboxes + bulk/all check-in;
                     attendance stats strip (today/week/month/total); log filter by member name

DEEP API AUDIT COMPLETED (2026-06-02):
================================================================================

All bigyes template fetch() calls audited against vessel_engine/routes.py.
Every response shape verified against what templates actually read. Key fixes:

- api_classes_list: wrapped in {ok, classes:[]} with title/schedule fields
- api_comms/send-blast: returns {status:'yes_and', count, log_id}
- api_comms/log/<id>: returns full log object for renderTxDetail()
- api_inbox/messages: returns {ok, notifications:[]} (not messages=[])
- api_person/bulk-upload: handles FormData CSV upload, returns arrays not int
- api_profile/change-password: was stub — now real bcrypt verify + DB update
- api_profile/update-self: handles first_name+last_name, bio, avatar; returns
  name/initials/avatar_url for JS UI refresh
- api_person/update-details: accepts person_id (admin.html) OR user_id
- api_show/finances/fee + ticket-tiers/add: return proper objects not just ok
- api_backstage/scenes/save: returns scene object for _sceneLog.push()
- api_shift/claim|drop: award/deduct 20 pts, return new_balance
- api_reports/*: return correct named fields (students, shows, monthly_*)
- api_spontaneity/pool/<id>: added PUT method for scene_library saves
- api_challenge/accept: returns challenge_id, prompt, difficulty, seconds_left

================================================================================

SAFEGUARDS CONFIRMED:
- No auth tables exist in vessel-level DBs (persons/identities live exclusively in kotodama.db)
- KamiSama admin record untouched; login credentials remain operational at port 5004
- Both vessels report status=active in the platform registry
================================================================================

SWITCH VIEW FIX + BIGYES SEEDING (2026-06-02):
================================================================================

BUG: /switch-view and /switch-role routes returned 403 for all users except
the single owner account. ROLE_REDIRECT pointed all roles to /dashboard, which
always rendered admin.html regardless of active role.

ROOT CAUSES (3):
  1. vessel_engine/routes.py — permission check only allowed is_owner=True users.
     Stage managers (identity_type='stage_manager') were blocked.
  2. vessel_engine/auth.py — vessel_active_role session key only applied to
     identity_type when is_owner=True. Stage managers could store the role in
     session but it was never activated.
  3. ROLE_REDIRECT mapped teacher and student to /dashboard, which always
     rendered admin.html (Stage Manager view) for BigYes.

FIXES:
  - vessel_engine/routes.py:
      Added _CAN_SWITCH = {'owner','stage_manager'} and _can_switch_view(identity)
      helper that reads g.original_identity_type (not the session-overridden value).
      ROLE_REDIRECT: teacher -> /ensemble-room, student -> /backstage/callboard.
      Both switch_role and switch_view now use _can_switch_view.
  - vessel_engine/auth.py:
      Saves g.original_identity_type before any session override.
      Applies vessel_active_role when is_owner OR identity_type='stage_manager'.
  - vessel_engine/renderer.py:
      is_sm_user computed from is_sm_admin (is_owner OR original_type='stage_manager')
      so the scene-switcher stays visible while an SM previews teacher/student view.

BIGYES SEED (scripts/seed_bigyes.py — re-runnable, skips existing):
  31 users: password yesand123, must_change_password=1 for all
    - 3 Stage Managers: maya@, leo@, priya@bigyes.local
    - 10 Teachers: james@, sofia@, ben@, amara@, tom@, chloe@, ravi@, nadia@,
                   marcus@, ingrid@bigyes.local
    - 18 Students:  lucas@, emma@, kai@, aisha@, diego@, yuki@, fatima@,
                    oliver@, zara@, mateo@, hana@, chris@, sara@, jordan@,
                    leila@, nico@, amelia@, sven@bigyes.local
  Seeded into both kotodama.db (persons + identities) and
  instances/bigyes/bigyes.db (by_clients).

================================================================================

================================================================================
MESSAGING SYSTEM EXPANSION (2026-06-02 — Class Roster Message All):
================================================================================

- Inside instances/bigyes/templates/ensemble_room.html:
  - Implemented cmMsgAll to clear previous selections, add all students in the class to _msgSelected, close the class roster modal, and open the message drawer.
  - Implemented cmMsgOne to clear selections, add a single student to _msgSelected, close the class roster modal, and open the message drawer.
  - Modified openMsgModal to prevent auto-selecting the active class ID if recipients have already been populated.

================================================================================

FLASK-BABEL MULTILINGUAL SYSTEM (2026-06-03):

**Overview:** Flask-Babel 4.0.0 installed system-wide to support per-vessel localisation.
Each vessel declares its primary language and optional multilingual-switching capability
through two new Runes keys. The translation pipeline is fully isolated — each vessel owns
its own `instances/<slug>/translations/` directory and compiled .mo files.

**New Rune Keys (encrypted in `vessels.runes`):**
- `base_language` (str, default 'en') — BCP-47 primary locale; always active.
- `allow_multilang` (bool, default False) — when True, exposes locale switcher in navbar and honours `session['vessel_locale']`.

**Locale Resolution Order (locale_selector in app.py):**
1. Admin path (no g.tenant) → None → Flask-Babel falls back to default_locale='en'
2. allow_multilang=False/absent → return base_language
3. allow_multilang=True → session['vessel_locale'] if set, else base_language

**Per-Vessel Translation Directory:**
- Set in `_update_babel_translation_dir` before_request (runs after resolve_tenant).
- Points `app.extensions['babel'].translation_directories` to `instances/<slug>/translations/`.
- Thread-safe: Gunicorn sync workers are single-process per request.
- Translations are scanned from .mo files; `vessel_supported_locales` in template context
  reflects compiled locales in real time.

**New Route:**  GET /set-locale?locale=<code>&next=<path>
- Validates locale code against BCP-47 pattern; stores in session['vessel_locale'].
- No-op for monolingual vessels (session key ignored by locale_selector when allow_multilang=False).

**Template Context Variables (injected by vessel_engine/renderer.py):**
- `vessel_current_locale` — active locale string (e.g. 'en', 'es', 'ca')
- `vessel_allow_multilang` — bool, from runes
- `vessel_base_language` — string, from runes
- `vessel_supported_locales` — sorted list of locale codes with compiled .mo files

**Language Selector:** Present in all 7 vessel base.html files. Hidden via Jinja unless
`vessel_allow_multilang and vessel_supported_locales` — so completely invisible until
translations are compiled and the rune is enabled. All `<html>` tags updated to use
`lang="{{ vessel_current_locale }}"`.

**Translation Compilation Script:** `scripts/compile_translations.sh <vessel_slug> [locale]`
- Step 1: pybabel extract → messages.pot
- Step 2: pybabel init (new locale) or pybabel update (existing)
- Step 3: pybabel compile → .mo files

**Files Modified:**
- requirements.txt — Flask-Babel==4.0.0 added
- extensions.py — babel = Babel() instance
- app.py — babel.init_app() + locale_selector + before_request translation dir hook
- vessel_engine/routes.py — /set-locale route
- vessel_engine/renderer.py — _get_vessel_supported_locales() helper + 4 new context vars
- kotodama_admin/routes.py — base_language + allow_multilang parsed in inscribe_runes POST
- (removed 2026-11-11) kotodama_admin/templates/inscribe_runes.html — Runes now edited only in the Scrying Pool dialog
- templates_forge/school|dojo|gym/templates/base.html — lang attr + locale selector
- instances/bigyes|rayfitness|testgym/templates/base.html — lang attr + locale selector
- instances/dojodesk/templates/shared/base.html — existing lang selector gated by allow_multilang
- scripts/compile_translations.sh — new extraction/compilation script

================================================================================


## API Key Storage & Resolution (2026-06-03)

**Problem Solved:** API keys saved via the Scrying Pool (inscribe_runes) were stored in vessel
Runes (encrypted DB) but never consulted by services — all services read only from os.environ.
The `get_resend` import in vessel_engine/routes.py also referenced a non-existent public function.

**Solution: Three-layer key resolution**

`shared_backend/services/tenant_service.py` — new helper:
```
get_vessel_api_key(config, key_name, env_fallback=None) -> str | None
```
Lookup order:
  1. config['api_keys'][key_name]    — per-vessel Runes (highest precedence)
  2. os.environ[env_fallback]        — explicit env var override (if arg supplied)
  3. os.environ[key_name.upper()]    — conventional uppercased name
  4. None                            — absent everywhere

`shared_backend/services/email_service.py` — refactored:
- `_get_client()` → renamed to `get_resend(vessel_config=None)` (public, fixes broken import)
- All `send_*` functions accept optional `vessel_config` and pass it to `get_resend`
- When vessel_config is provided, the per-vessel Resend key in Runes is used; falls back to
  the platform-wide RESEND_API_KEY env var

**New Platform-Level Keys (.env.example + app.config):**
- `RENDER_API_KEY`    — Render personal API token for programmatic deploy triggers
- `RENDER_SERVICE_ID` — Target Render service ID (srv-xxx…)
Both are loaded into `app.config` via `app.py` and documented in `.env.example`.

**Files Modified:**
- shared_backend/services/tenant_service.py — get_vessel_api_key() added
- shared_backend/services/email_service.py — get_resend() public + vessel_config threading
- app.py — RENDER_API_KEY + RENDER_SERVICE_ID loaded into app.config
- .env.example — RENDER_API_KEY + RENDER_SERVICE_ID slots added

================================================================================

================================================================================
DEPLOYMENT LAYER: RENDER.COM PRODUCTION CONFIGURATION
Date: 2026-06-03
================================================================================

## Production Stack

| Layer              | Technology                                      |
|--------------------|-------------------------------------------------|
| Host               | Render.com (Starter plan, Oregon region)        |
| WSGI server        | Gunicorn 21.x — 2 sync workers                  |
| Database           | SQLite (WAL mode) on Render Persistent Disk     |
| Persistent disk    | /var/data — 1 GB, survives deploys & restarts   |
| Domain             | kotodamaapp.com (apex + wildcard *.kotodamaapp) |
| TLS                | Render-managed Let's Encrypt (auto-renew)       |

**Note:** An earlier entry in this file listed PostgreSQL as "Production Core" —
that plan was superseded. Production runs SQLite on a persistent disk. SQLite
with WAL mode and 2 gunicorn sync workers handles expected multi-tenant load.
Migrate to PostgreSQL only if write-concurrency becomes a bottleneck.

## Persistent Disk Layout

    /var/data/
    ├── kotodama.db              # Platform DB (vessels table, KamiSama account)
    └── instances/
        ├── bigyes/
        │   └── bigyes.db
        ├── dojodesk/
        │   └── dojodesk.db
        └── <slug>/
            └── <slug>.db

Env vars that map to this layout:
  PLATFORM_DB_PATH=/var/data/kotodama.db
  INSTANCES_DIR=/var/data/instances

## Subdomain Routing Strategy

Vessel routing uses the HTTP Host header — no Render-specific config needed
beyond adding the wildcard custom domain. Flow:

  Request: https://bigyes.kotodamaapp.com/dashboard
    DNS: *.kotodamaapp.com CNAME <service>.onrender.com
    app.py before_request → resolve_tenant()
      host = "bigyes.kotodamaapp.com"
      slug = host.split('.')[0]  →  "bigyes"
      SELECT * FROM vessels WHERE vessel_slug = 'bigyes' AND status = 'active'
      g.tenant = <row>

Admin path (The Scrying Pool) bypasses tenant resolution entirely via the
ADMIN_SECRET_PATH prefix check.

## Production Files Added

  render.yaml       — Render Blueprint (service, disk, env var declarations)
  gunicorn.conf.py  — Worker count, port binding ($PORT), timeouts, logging
  start.sh          — Pre-start: mkdir data dirs, run db_init.py on first boot

## DNS Records Required (kotodamaapp.com)

  Type   Name   Value                              Purpose
  A      @      <Render IP from dashboard>         Apex domain → Render
  CNAME  www    <service>.onrender.com             www subdomain
  CNAME  *      <service>.onrender.com             Wildcard vessel subdomains

Render also requires a TXT record for wildcard TLS (DNS-01 ACME challenge).
The exact record value is shown in the Render dashboard when you add
*.kotodamaapp.com as a custom domain.

================================================================================
INGESTION PIPELINE UPGRADE & OWNER PERMISSION LOCKOUT FIX (2026-06-03):
================================================================================

TASK 1 — Bulk upload passwords column (vessel_engine/routes.py):
  _bulk_resolve_password(row): reads optional 'passwords'/'password' column;
    falls back to VESSEL_INIT_PASSPHRASE env var ('change_me_on_first_login' default).
  _bulk_apply_password(email, raw): bcrypt-hashes the plaintext and writes to
    persons.password_hash IF a platform account exists for that email.
  api_person_bulk_upload: now calls both helpers for every row (JSON + file path).
    Always sets must_change_password=1 on the vessel client row so the
    first-login forced-change flow fires regardless of password source.

TASK 2 — Vessel Owner finance permission lockout fix:
  ROOT CAUSE: owner's identities.can_view_finances defaults to 0; template gates
    rendered with {% if can_view_finances %} hid the Access Control panel entirely,
    preventing the owner from toggling the flag for any staff member.

  FIXES (3 files):
    vessel_engine/renderer.py:
      can_view_finances context key now resolves True when is_owner is True,
      bypassing the identity row's flag value for owner sessions.
    vessel_engine/auth.py (require_finance_access):
      Gate changed from `is_owner AND can_view_finances` to
      `is_owner OR can_view_finances`. Ownership alone is now sufficient to
      access finance routes; can_view_finances remains an additive grant for staff.
    vessel_engine/routes.py (api_person_set_financial_access):
      Decorator upgraded from @require_vessel_auth to @require_owner_access.
      Only vessel owners may toggle the can_view_finances flag for others.

================================================================================

================================================================================
SMTP PIPELINE & FORGOT-PASSWORD RECOVERY (2026-06-03):
================================================================================

GOAL 1 — Production SMTP Pipeline (shared_backend/services/email_service.py):
  _smtp_config():
    Reads SMTP_SERVER, SMTP_PORT (default 587), SMTP_USERNAME, SMTP_PASSWORD
    from Render env vars. Returns dict or None when unconfigured.
  _send_via_smtp(to, subject, html, cfg):
    Opens a fresh smtplib connection per call (inherently thread-safe).
    Uses SMTP_SSL for port 465; STARTTLS upgrade for 587/25.
  _send() transport priority updated:
    1. SMTP  (SMTP_SERVER env var present) — Render production path
    2. Resend (per-vessel Runes key or RESEND_API_KEY) — existing API path
    3. Dev log (no transport configured) — local development fallback

GOAL 2 — Forgot-Password / Reset-Password Flow:
  TOKEN DESIGN:
    raw_token = secrets.token_urlsafe(32) — travels in email URL only, never stored
    stored_token = SHA-256(raw_token)     — persisted in persons.reset_token
    Prevents DB read from yielding a usable token even under compromise.

  DB CHANGE (db_init.py + kotodama.db):
    persons table: added reset_token TEXT, reset_token_expiry TEXT columns.
    migrate_persons_reset_columns(): idempotent ALTER TABLE helper called from
    create_app() on every cold start.

  ROUTES (vessel_engine/routes.py):
    GET/POST /forgot-password  → forgot_password()
      POST: looks up email in persons+identities (current vessel only),
      generates token, stores SHA-256 digest + 30-min expiry, dispatches reset
      email via email_service.send_password_reset_email(). Always returns a
      generic "check your inbox" message (prevents user enumeration).
    GET/POST /reset-password/<raw_token> → reset_password(raw_token)
      GET: validates token hash + expiry; renders form or invalid-link error.
      POST: validates passwords (min 8 chars, match), bcrypt-hashes new password,
      writes to persons.password_hash, NULLs reset_token + reset_token_expiry.
      Redirects to /login?reset=1 on success.
    Both routes rate-limited (5/min forgot, 10/min reset).

  EMAIL (shared_backend/services/email_service.py):
    send_password_reset_email(to_email, full_name, tenant_name, reset_url,
                               expiry_minutes, vessel_config):
      Dispatches branded reset email with CTA button and 30-min expiry notice.

  TEMPLATES (all three archetypes):
    templates_forge/{school,dojo,gym}/templates/forgot_password.html
    templates_forge/{school,dojo,gym}/templates/reset_password.html
    login.html (all three archetypes): added "Forgot your password?" link and
      success toast for ?reset=1 post-reset redirect.

================================================================================
SESSION 2026-06-03 — BigYes Vessel: Multi-Select Bulk Soft-Delete + 24-Hour Undo
================================================================================

  SCOPE: BigYes vessel (instances/bigyes) — Performers (users), Shows & Bookings,
  Classes & Cohorts. Adds checkbox multi-select across all three entity lists,
  a global floating action bar, a theater-themed improv confirmation modal, and a
  24-hour undo window backed by a soft-delete architecture.

  DB SCHEMA CHANGES (bigyes.db — by_clients, by_shows, by_classes):
    Added columns: deleted_at TIMESTAMP (NULL = live), restorable_until TIMESTAMP.
    Migration applied directly via sqlite3 ALTER TABLE; also executed idempotently
    at query time via _ensure_soft_delete_cols() in db_helpers.py.

  VESSEL ENGINE (vessel_engine/db_helpers.py):
    _ensure_soft_delete_cols(db, table): idempotent ALTER TABLE for deleted_at +
      restorable_until; silences OperationalError when columns already exist.
    soft_delete_members_bulk(tenant, ids): marks by_clients rows with deleted_at=now,
      restorable_until=now+24h via UPDATE ... WHERE id IN (...).
    soft_delete_shows_bulk(tenant, ids): same for by_shows.
    soft_delete_classes_bulk(tenant, ids): same for by_classes.
    restore_bulk(tenant, entity_type, ids): clears deleted_at/restorable_until WHERE
      restorable_until >= now; no-ops on expired windows.
    get_clients(), get_clients_as_users(), get_shows(), get_classes(): all updated to
      filter WHERE deleted_at IS NULL; _ensure_soft_delete_cols() called on each.

  ROUTES (vessel_engine/routes.py):
    POST /api/members/bulk-delete → soft_delete_members_bulk; returns {"ok", "deleted", "entity_type"}.
    POST /api/shows/bulk-delete   → soft_delete_shows_bulk.
    POST /api/classes/bulk-delete → soft_delete_classes_bulk.
    POST /api/bulk-restore        → restore_bulk; accepts {"ids", "entity_type"}.

  FRONTEND (instances/bigyes/templates/):
    admin.html:
      - Roster table thead: added select-all checkbox <th> (class=bulk-select-all,
        data-entity="member") as first column.
      - rowHTML() JS function: added checkbox <td> (class=bulk-row-check,
        data-entity="member", data-id) as first cell of each roster row.
      - Injected global FAB (#bulk-fab): fixed bottom center bar, shows selection
        count, Clear button, and "Bulk Delete" trigger.
      - Injected #modal-improv-warn: theater-themed "YES, AND..." confirmation modal
        with golden-yellow quote box and tomato "Drop the Curtain" CTA.
      - Injected bulk-select JS IIFE: manages _sel { member, show, class } Sets,
        delegates .change on .bulk-row-check / .bulk-select-all, fires per-entity
        API calls in parallel, fades deleted DOM rows, shows undo banner.
    classes.html:
      - All three class card loops (active/future/past): added relative positioning,
        data-class-id attribute, and checkbox overlay <label> (top-2 right-2, z-10)
        with stopPropagation to prevent panel open.
      - Same FAB, improv modal, and JS IIFE as admin.html with classes-scoped toast.
    partials/_shows_bookings_js.html:
      - sbRender() card template: added data-show-id to card root div and a checkbox
        overlay <label> (absolute top-2 right-2) with data-entity="show".

  UX FLOW:
    1. User checks one or more rows/cards → FAB appears with live count.
    2. FAB "Bulk Delete" → improv modal with theater copy + count.
    3. "Drop the Curtain" → parallel API calls → DOM fade-out → undo banner.
    4. "Undo" within 12s banner (or within 24h via manual call) → /api/bulk-restore
       → page reloads with restored rows.
    5. After 24h: restorable_until < now → restore_bulk no-ops; rows remain hidden.

================================================================================

TASK — CSV + XLSX dual-format bulk upload (2026-06-03):
  NEW MODULE: shared_backend/utils/parsers.py
    parse_bulk_upload_file(file_storage): public entry-point; dispatches on
      filename extension (.csv → _parse_csv, .xlsx → _parse_xlsx).
    _parse_csv: decodes utf-8-sig, routes stream through csv.DictReader.
    _parse_xlsx: openpyxl.load_workbook (read_only, data_only); iterates active
      sheet; treats row 0 as headers.
    _resolve_header(raw_header): case-fold alias lookup → canonical key.
    _normalise_row(raw): maps arbitrary headers to canonical five-key structure
      {name, email, role_type, identity, password}; applies defaults
      role_type='Patron', identity='student' for missing/blank columns.

  UPDATED: vessel_engine/routes.py — api_person_bulk_upload (file path)
    - Extension gate: rejects anything that is not .csv or .xlsx with 400.
    - Calls parse_bulk_upload_file(f) → normalised rows.
    - Passes row['role_type'] and row['identity'] to update_client_extended
      (parser defaults applied upstream — route no longer hard-codes 'student').
    - Password column handled via existing _bulk_resolve_password fallback chain.

  DEPENDENCY ADDED: openpyxl==3.1.2 (requirements.txt + venv).

================================================================================
SESSION 2026-06-04 — BigYes Vessel: Checkbox High-Visibility UI Overhaul

  SCOPE: instances/bigyes/templates/ — global design token stylesheet + all
  roster-table, cast-picker, and class-picker checkbox occurrences.

  CHANGE SUMMARY:
  base.html (<style> block) — Added global input[type="checkbox"]:not(.sr-only)
    CSS rule block:
    - appearance:none / -webkit-appearance:none — disables native OS rendering.
    - Dimensions: 15×15 px, border-radius:3px.
    - Border: 2px solid #000 at all states (unchecked, checked, hover).
    - Background default: var(--by-bg); on :checked → #FACC15 (yellow-400).
    - Checkmark: ::after pseudo-element, rotated L-shape in #000.
    - Focus ring: box-shadow double-ring (white 2px + black 4px) on :focus-visible.
    - Hover (unchecked): background steps up to var(--by-bg-3).
    - flex-shrink:0 enforced globally to prevent layout squeeze in flex rows.
    - sr-only checkboxes (toggle peers) excluded via :not(.sr-only).

  INLINE STYLE CLEANUP — removed conflicting inline declarations from:
    admin.html:
      volOnly filter pill        — removed style="background:var(--by-bg)"
      roster-select-all thead   — removed style="background:var(--by-bg);"
      bulk-row-check JS string  — removed style="background:var(--by-bg);"
      cast-pick JS string       — removed style="background:var(--by-bg);"
      roster-student JS string  — removed accent-color + flex-shrink inline
    classes.html:
      cast-pick JS string       — removed style="background:var(--by-bg);"
      roster-student JS string  — removed accent-color + flex-shrink inline
    ensemble_room.html:
      class-picker JS string    — removed accent-color + flex-shrink inline

================================================================================
SESSION 2026-06-04 — Vessel Backup/Restore/Redeploy Engine (Safe Snapshot & Recovery)
================================================================================

PROBLEM STATEMENT:
  Redeploying a vessel (e.g., rayfitness) failed with "Instance directory already exists"
  if the instances/[slug] folder contained any files. No backup mechanism existed.
  This blocked the ability to redeploy vessels after local testing or when recovering
  from a broken deployment state.

SOLUTION: Three-tier backup/restore/redeploy system:

1. **NEW MODULE** — vessel_backup_restore.py (250 lines)
   - backup_vessel(project_root, slug) → creates 7z archive of instances/[slug]/*
     Location: backups/[slug]/{slug}_{YYYYMMDD_HHMMSS}.7z
     Excludes .git folder (preserves submodule metadata).
     Returns dict: {backup_file, backup_path, size_mb, timestamp}
   
   - restore_vessel(project_root, slug, backup_filename, skip_git=True)
     Decompresses 7z over instances/[slug]/ folder (non-destructive).
     skip_git=True prevents extracting .git from backup (preserves submodule state).
     Returns dict: {status, backup_file, instance_path, files_restored, skip_git}
   
   - clean_vessel(project_root, slug, preserve_git=True)
     Safely removes instances/[slug]/* contents.
     preserve_git=True backs up .git before deletion, then restores it after cleaning.
     Returns dict: {status, slug, instance_path, preserve_git, cleaned_at}
   
   - list_backups(project_root, slug) → list[dict]
     Enumerates all 7z files in backups/[slug]/ directory.
     Parses timestamp from filename; returns filename, timestamp, size_mb, path.
   
   - get_backup_dir(project_root) + get_vessel_backup_dir(project_root, slug)
     Utility methods for directory resolution and creation.

2. **PROVISION SCRIPT UPDATES** — scripts/provision_new_instance.py
   - validate_inputs(slug, subdomain, archetype, instances_dir, forge_dir, force_clean=False)
     Added force_clean parameter. When True, allows reprovisioning over existing folder.
     Raises FileExistsError only if folder exists AND force_clean=False.
   
   - copy_archetype(slug, archetype, instances_dir, forge_dir, force_clean=False)
     When force_clean=True and instance folder exists:
       1. Calls clean_vessel(preserve_git=True) to remove files
       2. Preserves .git submodule state
       3. Then copies fresh archetype files
     Falls back to merging files if folder exists but wasn't force-cleaned.
   
   - provision(slug, name, subdomain, archetype, custom_domain, enable_git, force_clean=False)
     Added force_clean parameter.
     Added debug message "Mode: REDEPLOY (force_clean=True)" when active.
     Passes force_clean to validate_inputs and copy_archetype.
   
   - main() — CLI flag --force-clean added
     Usage: python scripts/provision_new_instance.py --slug rayfitness --archetype gym --force-clean

3. **NEW ADMIN ROUTES** — kotodama_admin/routes.py (150 lines)
   - GET/POST /vessels/<slug>/backup
     GET: displays list of existing backups, "Create Backup Now" button
     POST: triggers backup_vessel(); logs to platform_audit_log
     Template: vessel_backup.html
   
   - GET/POST /vessels/<slug>/restore
     GET: displays list of available backups with restore form
     POST: restores from selected backup_filename; logs to audit
     Template: vessel_restore.html
   
   - GET/POST /vessels/<slug>/redeploy
     GET: displays confirmation prompt with warnings
     POST (confirm_redeploy='yes'):
       1. Auto-creates pre-redeploy backup (logged but not fatal on failure)
       2. Calls clean_vessel(preserve_git=True)
       3. Calls provision(..., force_clean=False) to reprovision
       4. Logs vessel_redeployed action to audit
     Template: vessel_redeploy.html

4. **NEW TEMPLATES** — kotodama_admin/templates/
   - vessel_backup.html: Hero panel for "Quick Backup Now", table of existing backups
   - vessel_restore.html: Backup selector dropdown, restore button, list of available backups
   - vessel_redeploy.html: ⚠ critical action warning, confirmation form (type 'yes'),
     links to backup/restore

5. **VESSEL DETAIL UPDATE** — vessel_detail.html
   Added three new action buttons in the status bar:
     📦 Backup  → /vessels/<slug>/backup
     ↑ Restore → /vessels/<slug>/restore
     ⚡ Redeploy → /vessels/<slug>/redeploy (red warning color)

WORKFLOW EXAMPLES:

Example A — Safe Redeploy (rayfitness):
  1. Scrying Pool → Vessels → rayfitness detail
  2. Click ⚡ Redeploy
  3. Read warning; type "yes" in confirmation field
  4. Click "Redeploy Now"
  5. System:
     - Creates backups/rayfitness/rayfitness_20260604_143022.7z
     - Removes instances/rayfitness/* (preserves .git)
     - Reprovisions from templates_forge/gym/
     - Redirects to vessel detail with "restart app" message
  6. Restart Flask app → instances/rayfitness/ is fresh from archetype

Example B — Restore from Backup:
  1. Scrying Pool → Vessels → rayfitness detail
  2. Click ↑ Restore
  3. Select backup timestamp from dropdown
  4. Click "Restore from Backup"
  5. System extracts 7z over instances/rayfitness/
  6. Preserves .git (not overwritten)
  7. Restart app → instance loaded from restored state

Example C — Manual Redeploy (CLI):
  ```bash
  python scripts/provision_new_instance.py \
    --slug rayfitness \
    --name "RayFitness" \
    --subdomain rayfitness.localhost \
    --archetype gym \
    --force-clean
  ```

SECURITY & SAFETY:
  - Backups stored in backups/[slug]/ alongside instances/ (both in project root)
  - .git submodule metadata preserved across all operations (restore, clean, redeploy)
  - Clean operation uses temporary .git_temp_backup to ensure atomicity
  - No files outside instances/[slug] are modified (Wealth Tapestry DB preserved)
  - All actions logged to platform_audit_log with actor email and timestamp
  - Redeploy confirms with typed "yes" to prevent accidental activation

7Z FORMAT RATIONALE:
  - High compression ratio (reduces backup file size vs. tar.gz)
  - Single-file archive (simple storage + transfer)
  - Excludes .git via -x!.git flag (preserves submodule state)
  - py7zr library (pure Python, no system binary required initially)
  - Note: System 7z binary required for production; include in Render start.sh

REQUIREMENTS:
  - py7zr==0.21.1 already in requirements.txt
  - For full 7z support (production Render): apt-get install p7zip-full

LOGS CREATED BY THIS SESSION:
  - vessel_backup_restore.py (new module, 280 lines)
  - vessel_backup.html (new template)
  - vessel_restore.html (new template)
  - vessel_redeploy.html (new template)
  - vessel_detail.html (updated with backup/restore/redeploy buttons)
  - provision_new_instance.py (updated with force_clean logic)
  - kotodama_admin/routes.py (added 3 new routes + imports)
  - architecture.md (updated directory structure, vessel provisioning section)

================================================================================
SESSION 2026-06-04 — Force-Clean Redeploy UI + py7zr Integration

PROBLEM: 
  Users couldn't easily redeploy a vessel to production when the folder already
  existed (e.g., rayfitness had leftover files, blocking new provisioning).
  Required manual DB edits or force-delete, with no UI workflow.

SOLUTION: Three-part implementation

1. **py7zr Integration** — vessel_backup_restore.py
   CHANGED: Removed system 7z binary dependency.
   REASON: Pure Python py7zr library (already in requirements.txt) works everywhere.
   
   - backup_vessel() now uses py7zr.SevenZipFile(backup_path, 'w')
     Walks instance folder, skips .git, writes files to archive.
   - restore_vessel() now uses py7zr.SevenZipFile(backup_path, 'r')
     Extracts archive, optionally filters out .git to preserve submodule state.
   - Both functions: zero shell commands, pure Python, works in venv without binary install.

2. **Force-Clean Redeploy via Conjure Modal** — base_admin.html + kotodama_admin/routes.py
   ADDED: "Redeploy Existing Vessel" checkbox in the Conjure form (red warning style).
   
   - conjure_vessel() now accepts force_clean parameter
   - When force_clean=True, provision() is called with force_clean=True
   - provision() detects existing folder, cleans it, reprovisions from archetype
   - When force_clean=False (default): raises FileExistsError as before (safe default)
   
   WORKFLOW:
     1. Try to Conjure rayfitness → folder exists
     2. Check "Redeploy Existing Vessel" checkbox
     3. Click "Begin the Ritual"
     4. System: clean folder + reprovision gym archetype
     5. Restart app
     6. Upload staging backup via ↑ Restore UI
     7. Restart app again → vessel live with data

3. **File Upload Restore UI** — vessel_restore.html + kotodama_admin/routes.py
   ADDED: File upload input (<input type="file" name="uploaded_backup" accept=".7z">)
   ADDED: vessel_restore route now handles multipart/form-data
   
   - Uploaded .7z file saved to backups/[slug]/ with timestamp
   - Immediately extracted via restore_vessel()
   - No manual file placement needed
   - Works from Render dashboard (no SSH required)

IMPLEMENTATION DETAILS:

kotodama_admin/routes.py — conjure_vessel():
  - Added force_clean = 'force_clean' in request.form check
  - Passes force_clean to provision()
  - Catches FileExistsError and suggests redeploy option
  - Logs force_clean=True/False to platform_audit_log

kotodama_admin/routes.py — vessel_restore():
  - Check for 'uploaded_backup' in request.files
  - Save to backups/[slug]/{slug}_uploaded_{TIMESTAMP}.7z
  - Call restore_vessel() with uploaded filename
  - Fallback to dropdown selection if no file uploaded

base_admin.html — conjure modal:
  - Added <label> with force_clean checkbox
  - Red warning style (border-left red, background red tint)
  - Label: "Redeploy Existing Vessel (clean & overwrite if folder exists)"

PRODUCTION WORKFLOW (No DB edits, no SSH):
  1. Conjure rayfitness with force_clean checkbox
  2. App restarts (clean folder, fresh gym archetype)
  3. Go to Restore → upload .7z from staging
  4. App restarts → rayfitness live with data

BACKWARD COMPATIBILITY:
  - Default: force_clean=False → old behavior (errors on existing folder)
  - Opt-in: Check "Redeploy" checkbox → new behavior (clean + reprovision)
  - No breaking changes to CLI or provision() when called without force_clean

DEPENDENCY:
  - py7zr==0.21.1 already in requirements.txt
  - No new system dependencies (no 7z binary needed)
  - Works in venv, production, anywhere Python runs

================================================================================
SESSION 2026-06-04 — Bulk Upload Soft-Delete Revival Collision Fix

  SCOPE: vessel_engine/db_helpers.py + vessel_engine/routes.py

  PROBLEM:
    api_person_bulk_upload ran revive_soft_deleted_client() as a pre-scan before
    calling create_client(). If the pre-scan missed a soft-deleted collision
    (e.g. expired restorable_until window still holding the UNIQUE email slot,
    or a connection-isolation edge case), create_client() raised IntegrityError
    and the row was silently skipped — leaving the soft-deleted record unrevived.

  FIX — vessel_engine/db_helpers.py:
    NEW: revive_and_overwrite_soft_deleted_client(tenant, email, full_name,
           role_type, identity) -> str | None
      - Secondary interception layer for IntegrityError rescue paths.
      - Queries {p}_clients WHERE LOWER(email) = LOWER(?) AND deleted_at IS NOT NULL.
      - On match: single atomic UPDATE clears deleted_at + restorable_until,
        force-sets is_active = 1, and overwrites full_name, role_type, identity.
      - Returns client UUID on revival; None if no soft-deleted row found
        (caller treats as confirmed active collision and skips).

  FIX — vessel_engine/routes.py — api_person_bulk_upload:
    Import: revive_and_overwrite_soft_deleted_client added to db_helpers import block.
    JSON path + file upload path IntegrityError handlers updated identically:
      except sqlite3.IntegrityError:
        → calls revive_and_overwrite_soft_deleted_client()
        → on revival: mirrors platform row via revive_soft_deleted_person()
        → on failure: falls through to existing skip logic
    Execution continues after revival — update_client_extended() +
    _bulk_apply_password() + get_clients_as_users() roster bind all fire as usual,
    ensuring the revived member appears immediately in the roster list view.

================================================================================

================================================================================
SESSION 2026-06-04 — Volunteer Shift Assignment Email (Transactional Notification)
================================================================================

TRIGGER: Stage manager calls POST /api/shift/admin-assign with {shift_id, student_id}.
  After assign_shift() sets status='requested', the route dispatches a notification
  email to the assigned student requesting their accept/decline response.

NEW FUNCTION — shared_backend/services/email_service.py:
  send_shift_assignment_email(
      to_email:      str,       # Student's email address
      student_name:  str,       # Student display name
      tenant_name:   str,       # Vessel name (e.g. "BigYes Theatre")
      show_title:    str,       # Show the shift belongs to
      shift_role:    str,       # Shift role (Door | Bar | House Manager)
      show_date:     str,       # YYYY-MM-DD or formatted date string
      show_time:     str,       # Show time string
      profile_url:   str,       # Absolute URL to student profile page
      vessel_config: dict|None  # Vessel Runes for per-vessel Resend key
  ) -> bool
  Subject: "You've been assigned a volunteer shift — {tenant_name}"
  Design: BigYes brand tokens — parchment (#F4EEE2) body, night (#141210) header,
          marigold (#FFC629) accent + CTA button. Shift details in a bordered card.

ROUTE HOOK — vessel_engine/routes.py — api_shift_admin_assign():
  - Email is only sent when student_id is non-null (assignment, not clearance).
  - Fetches student via get_client(g.tenant, student_id).
  - Fetches shift+show details via get_student_shifts(g.tenant, student_id),
    filters to the matching shift_id for show_title, role, date, time.
  - profile_url = request.host_url.rstrip('/') + '/profile'
  - Email failure is caught and logged as WARNING — never blocks the JSON response.
  - Transport: follows existing email_service._send() priority
      1. SMTP (SMTP_SERVER env var)  — Render production path
      2. Resend API key              — per-vessel Runes or RESEND_API_KEY env
      3. Dev log                     — no-op stdout preview

FILES MODIFIED:
  - shared_backend/services/email_service.py — send_shift_assignment_email() added
  - vessel_engine/routes.py — api_shift_admin_assign() docstring + email hook

================================================================================


================================================================================
SESSION LOG — 2026-06-05: AVATAR SYSTEM, VOLUNTEER FIXES, CLASSMATES, MESSAGING
================================================================================

---

## 1. Avatar Character System (vessel_engine/renderer.py)

**Problem:** `char_avatars` was hardcoded to `[]`, so the 6 character options in the
personal-info config modal were invisible. Additionally, `char:N` keys stored in
`identities.avatar` were passed raw to templates — the `<img src>` received the
literal string "char:0" instead of a URL.

**Fix — renderer.py:**
- Added module-level constant `CHAR_AVATARS: list[dict]` with 6 improv-archetype
  entries. Each entry: `{"name": str, "url": str}`.
  Characters: The Director, The Thespian, The Method Actor, The Clown,
              The Storyteller, The Wildcard.
  Image provider: DiceBear Adventurer v9 via public CDN
  (`https://api.dicebear.com/9.x/adventurer/svg?seed=<name>&backgroundColor=<hex>`).
- Resolution logic added before context defaults:
  - If `raw_avatar.startswith('char:')` and index is valid → `resolved_avatar = CHAR_AVATARS[idx]['url']`
  - Otherwise `resolved_avatar = raw_avatar` (data URI or Supabase URL pass through)
- `current_user_avatar` now holds the **resolved URL** (for `<img src>`).
- `current_user_avatar_raw` retains the **raw DB value** (for character button highlight logic).
- Context defaults updated: `char_avatars = CHAR_AVATARS`, `char_avatars_json = json.dumps(CHAR_AVATARS)`.

**Template context variables (no change to names, now populated):**
- `char_avatars`      — list of `{name, url}` dicts (6 entries)
- `char_avatars_json` — JSON-serialised version for JS `const CHAR_AVATARS = ...`
- `current_user_avatar` — resolved URL (previously could be "char:0" string — now a real URL)
- `current_user_avatar_raw` — raw DB string ("char:0", "gradient", "data:…", or Supabase URL)

---

## 2. Supabase Storage Integration (avatar photo uploads)

**New file: shared_backend/utils/supabase_storage.py**
- `is_configured() -> bool` — returns True when SUPABASE_URL + SUPABASE_SERVICE_KEY are set.
- `upload_avatar(file_bytes, content_type) -> str` — uploads to `{SUPABASE_AVATAR_BUCKET}/` bucket,
  returns permanent public URL. Uses `requests.post` (no SDK dependency).
- `delete_avatar(public_url) -> None` — removes object from Supabase; silently ignores errors.
- Storage base: `{SUPABASE_URL}/storage/v1/object`
- Auth header: `Authorization: Bearer {SUPABASE_SERVICE_KEY}`

**New route: POST /api/profile/upload-avatar**
- File: `vessel_engine/routes.py` → `api_profile_upload_avatar()`
- Auth: `@require_vessel_auth`
- Accepts: multipart/form-data with field `avatar` (image/*, max 3 MB)
- Success: `{"ok": true, "url": "<supabase_public_url>"}`
- Not configured: `{"ok": false, "error": "...", "fallback": "base64"}` (HTTP 503)
- Oversized: HTTP 413. Non-image: HTTP 415.

**New .env variables (documented in .env.example):**
- `SUPABASE_URL`           — project URL from supabase.com → Settings → API
- `SUPABASE_SERVICE_KEY`   — service-role key (NOT anon key)
- `SUPABASE_AVATAR_BUCKET` — bucket name (default: `avatars`; create as public bucket)

**Frontend change: _user_config_modal.html — `cfgHandleUpload`**
- Converted from sync callback to `async function`.
- Step 1: crops/resizes to 200×200 JPEG locally (unchanged).
- Step 2: POSTs canvas blob to `/api/profile/upload-avatar` as FormData.
  - On success (`data.url`): stores Supabase URL in `_cfgUploadData`.
  - On `data.fallback === 'base64'` (Supabase not configured): stores base64 data URI.
  - On network error: silently falls back to base64.
- Backward compatible: vessels without Supabase set up continue storing base64 as before.

---

## 3. Volunteer Shift Name Resolution Fix

**Problem:** Volunteer shift slots in the stage manager view showed raw UUIDs instead of
names. `admin.html` resolved names via Jinja filter `users | selectattr('id', equalto,
shift.student_id)`. Superadmin-ghost rows are filtered from `all_users` for non-superadmin
callers, so ghost-assigned slots fell through to `shift.student_id` (UUID).

**Fix — vessel_engine/db_helpers.py — `get_shifts()`:**
- Changed `SELECT *` to `SELECT vs.*, c.full_name AS student_name LEFT JOIN {p}_clients c ON c.id = vs.student_id`.
- `student_name` is now always available in every shift row regardless of which users are
  visible in the runtime context.

**Fix — admin.html:**
- Added `{% set display_name = shift.student_name or (vol.name if vol else none) %}`.
- Renders `{{ display_name or 'Unknown user' }}` — UUID never surfaces.

**Fix — vessel_engine/routes.py (two slot-builder blocks):**
- Both the student (`/backstage/callboard`) and SM (`/volunteer-shifts`) slot builders
  previously built a separate `name_map` by querying `_clients IN (claimed_ids)`.
- Both now use `s.get('student_name')` directly (already resolved by the JOIN in `get_shifts`).
- Redundant `name_map` dict and extra DB query removed from both code paths.

**New unassign button — admin.html:**
- Each assigned shift row now has a `✕` button: `onclick="confirmUnassign(shiftId)"`.
- `confirmUnassign(shiftId)` POSTs to `/api/shift/admin-assign` with `student_id: null`,
  hitting the existing clear branch (`student_id = NULL, status = 'accepted'`).
- No backend changes needed; the route already documented this as the clear path.

**Fix — /volunteer-shifts student view (scoped to assigned-only + accept/decline flow):**
- Route (`vessel_engine/routes.py`) now calls `get_student_shifts(tenant, student_id)` instead
  of `get_shifts()` + `get_shows()`, so only shifts where `student_id = current_user` are sent
  to the template. All open/unassigned slots are invisible to students.
- Data shape changed: `shows_json` now carries `shifts[]` (not `slots[]`) with a `status` field
  (`'requested'` | `'accepted'`). Shows are derived from the JOIN in `get_student_shifts`.
- Route also resolves `sm_email` (first `identity='stage_manager'` row) and passes it to the
  template for the message flow.
- Template (`volunteer_shifts.html`) fully rewritten:
  - `requested` → shows Accept + Decline buttons; on accept, awards +20 pts and updates chip
    in-place; on decline, removes the row from the DOM.
  - `accepted` → shows "Accepted" chip + "Message Stage Manager" modal button. Decline is
    locked — students must contact the SM via the in-app message modal.
  - Modal POSTs to `/api/student/message/send` with `recipient_email = sm_email`.
  - No page reload required; client-side state mirrors server truth optimistically.

---

## 4. Owner Assignment to Classes (Hidden from Students)

**Problem:** Owner/superadmin ghost rows (emails in `_SUPERADMIN_EMAILS`) were filtered
from `all_users` in the admin context but NOT in:
- `/api/class/<class_id>/students` — student-facing class roster API.
- `get_students_for_messaging()` — messaging contact list.

**Fix — vessel_engine/routes.py — `api_class_students()`:**
- Added superadmin filter: when caller is not in `_SUPERADMIN_EMAILS`, removes superadmin
  emails from `all_clients` before building the roster response.
- Owners enrolled in a class (for challenge/shift access) are now invisible to students.

**Fix — vessel_engine/db_helpers.py — `get_students_for_messaging()`:**
- Added `hidden_emails: set | None = None` parameter.
- Rows whose email is in `hidden_emails` are skipped before categorisation.
- Call sites in `vessel_engine/routes.py` pass `hidden_emails=_SUPERADMIN_EMAILS`
  when the caller is not a superadmin.

---

## 5. Class Enrollment Seeding

**Script: scripts/seed_bigyes_activity.py — `ensure_enrollments()`**

**Problem:** `ensure_enrollments` bailed immediately if any enrollments existed, leaving
some classes with zero students.

**Rewrite:**
- Builds a set of `(client_id, class_id)` pairs already in `{p}_enrollments`.
- For each active class, counts current enrollment; if below `min_per_class` (default 4),
  picks random unenrolled students to fill the gap.
- Uses `INSERT OR IGNORE` — safe to re-run; existing rows are never touched.
- Prints count of new enrollments added.

**New CLI target:**
```
python scripts/seed_bigyes_activity.py enrollments
```
Added to `main()` dispatch and docstring. Runs before `attendance` in the `all` pass.

**Current BigYes class enrollment state (after seeding):**
All 9 classes have ≥ 4 students. Verified via `SELECT c.name, COUNT(e.id) FROM by_classes c LEFT JOIN by_enrollments e...`.

---

## 6. Scoped Messaging — Classmates Only

**vessel_engine/db_helpers.py — `get_students_for_messaging()`**

New parameter: `classmates_only: bool = True`
- When `True` (default for student callers), resolves the caller's `client_id` and queries
  all co-enrollees via self-join on `{p}_enrollments`.
- `students` bucket is restricted to that classmate set; `teachers` and `stage_managers`
  are always included regardless.
- When `False` (SM/teacher callers), returns all active students as before.

**Call sites updated (vessel_engine/routes.py):**
- Student dashboard route: passes `classmates_only = (_caller_identity == 'student')`.
- `/api/student/contacts` endpoint: same guard.
- Both also pass `hidden_emails = _SUPERADMIN_EMAILS` when caller is not superadmin.

**New context variable injected per student:**
- `contacts` dict: `{teachers: [...], students: [...]}` — now classmates-only for students.

---

## 7. Classmates Section in Student Class Cards

**instances/bigyes/templates/profile.html:**

Each class card (`.class-card`) now has a "Classmates" sub-section below the teacher row.
- Container: `<div id="classmates-<class_id>">` — one per enrolled class.
- On page load, `loadClassmates()` IIFE iterates all `[id^="classmates-"]` elements,
  fetches `/api/class/<class_id>/students`, filters out current user by email, renders up to 6.
- Each classmate row: gradient initials avatar (22px) + name + mail icon button.
- Mail icon calls `composeMsgTo(email, name)` → opens inbox compose pre-addressed.
- `_esc()` helper defined locally to sanitise injected strings.

**Context variable required:**
- `current_user_email` — already in renderer context; used to filter self from classmate list.

---

## 8. Inbox System — Sent Messages + composeMsgTo Fix

### 8a. Sent messages visible in inbox

**vessel_engine/db_helpers.py — `get_inbox_messages()`:**
- Now returns a merged, de-duplicated UNION of:
  - Received: `WHERE recipient_email = ?`
  - Sent: `WHERE sender_email = ? AND recipient_email != ?`
- Each row gets a `_is_sent: bool` flag.
- Result sorted by `created_at DESC`.
- Replies are still attached per thread.

**vessel_engine/routes.py — `api_inbox_messages()`:**
- Passes `is_sent` and `recipient_email` through to the JSON payload.
- Each notification object now includes: `is_sent`, `recipient_email`, `recipient_name`.

**instances/bigyes/templates/partials/_inbox_modal.html:**
- List renderer: unread dot suppressed for sent items; meta line shows `→ recipient@email`
  for sent items vs `from SenderName` for received.
- Thread header: shows `To recipient@email · date` for sent items.

### 8b. composeMsgTo race condition fix

**Root cause:** `inboxOpen()` fires an async fetch for messages, then auto-selects the first
message via `_select()`, which calls `_renderThread()` and overwrites the compose form that
`composeMsg()` had just rendered.

**Fix — _inbox_modal.html (inside IIFE):**
- Added `window.inboxOpenBlank()`: opens the panel (backdrop + CSS transform) without
  triggering the message fetch or auto-select. Safe to call when compose intent is known.

**Fix — composeMsg(preEmail):**
- Now accepts optional `preEmail` argument.
- Pre-selection of recipient now happens inside the contacts fetch `.then()` callback —
  no polling loop needed.
- Removed `hidden` class from `inbox-thread` in addition to setting inline `display:flex`
  (prevents Tailwind `hidden` class from fighting inline style).

**Fix — composeMsgTo(email, name):**
- Now calls `inboxOpenBlank()` + `composeMsg(email)`.
- Zero race conditions; compose form is rendered and recipient pre-selected cleanly.

### 8c. Teacher mail button in class card

**vessel_engine/routes.py — student dashboard route:**
- Builds `_teacher_email_map: dict[str, str]` by querying `{p}_clients WHERE identity='teacher'`
  and mapping `full_name → email`.
- Each shaped class object now includes `teacher_email` (resolved by name-match; empty string
  if teacher not found in clients).

**instances/bigyes/templates/profile.html — class card:**
- Teacher section restructured to `justify-between` flex row.
- When `c.teacher_email` is set, renders a full labelled "Message" button (larger than the
  per-student icon buttons) with hover inversion: `border-color:var(--by-ink)` → ink fill.
- Button calls `composeMsgTo(teacher_email, teacher_name)`.

### 8d. Admin mail modal — direct inbox delivery (bugfix 2026-06-05)

**Root cause:** `submitMailModal()` in admin.html always POSTed to `/api/comms/send-blast`
even when targeting a single person.  The blast backend checked `target.startswith('u')` to
detect a single-user target, but client IDs are UUIDs which rarely start with `'u'`, so the
branch never triggered — count fell through to `len(all_users)` (11), and no message was
ever persisted (the blast endpoint is an email-service stub).

**Fix — vessel_engine/routes.py:**
- New route `POST /api/admin/message/send`: looks up recipient by client UUID, calls
  `send_inbox_message()`, returns `{ok, status:'yes_and', count:1}`.

**Fix — instances/bigyes/templates/admin.html — `submitMailModal()`:**
- Detects group targets (`all_members`, `all_teachers`) vs single-user targets (any other
  value, i.e. a UUID).
- Group → `/api/comms/send-blast` with `{target_group, subject, message_body}`.
- Single → `/api/admin/message/send` with `{recipient_id, subject, message_body}`.

### 8e. Inbox badge auto-update via background polling (2026-06-05)

**Problem:** The unread badge on the mailbox icon only updated when the user opened the inbox.
New messages from the admin were invisible until the student manually opened the panel.

**Fix — vessel_engine/routes.py:**
- New route `GET /api/inbox/unread-count`: executes a single `COUNT(*)` query via
  `get_inbox_unread_count()` and returns `{ok, count}`. Cheap alternative to the full
  `/api/inbox/messages` fetch — used exclusively for background polling.

**Fix — instances/bigyes/templates/partials/_inbox_modal.html:**
- `_startBadgePoller()` IIFE at the bottom of the modal closure.
- Fires once immediately on page load (badge correct from first render).
- Then repeats via `setInterval` every 30 seconds.
- Skips the fetch while the panel is open (`_open === true`) — `inboxOpen()` already
  fetches the full message list and calls `_badge()` at that point.
- Errors caught and discarded silently; a network blip does not surface anything to the user.

---

## Summary of All Modified Files (2026-06-05 session)

| File | Change |
|---|---|
| `vessel_engine/renderer.py` | `CHAR_AVATARS` constant; `char:N` resolution; context defaults |
| `shared_backend/utils/supabase_storage.py` | **NEW** — Supabase Storage upload/delete helper |
| `vessel_engine/routes.py` | `/api/profile/upload-avatar` route; `api_class_students` superadmin filter; messaging `classmates_only`; teacher_email in shaped class; `is_sent`/`recipient_email` in inbox API; two `name_map` removals; `POST /api/admin/message/send`; `GET /api/inbox/unread-count` |
| `vessel_engine/db_helpers.py` | `get_shifts()` LEFT JOIN; `get_students_for_messaging()` hidden_emails + classmates_only; `get_inbox_messages()` UNION sent+received |
| `instances/bigyes/templates/admin.html` | `display_name` from `shift.student_name`; unassign `✕` button; `confirmUnassign()` JS; `submitMailModal()` single-user routing fix |
| `instances/bigyes/templates/profile.html` | Teacher mail button; classmates container divs; `loadClassmates()` IIFE; `_esc()` helper |
| `instances/bigyes/templates/partials/_inbox_modal.html` | `inboxOpenBlank()`; `composeMsg(preEmail)`; `composeMsgTo()` rewrite; sent-item list/thread rendering; `_startBadgePoller()` 30s unread-count poll |
| `instances/bigyes/templates/partials/_user_config_modal.html` | Async `cfgHandleUpload` with Supabase upload + base64 fallback |
| `scripts/seed_bigyes_activity.py` | `ensure_enrollments()` rewrite (min-per-class guarantee); `enrollments` CLI target |
| `.env.example` | `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_AVATAR_BUCKET` documented |

SESSION LOG — 2026-06-05: ENSEMBLE ROOM MESSAGING + SCRAPER FIXES

## 1. /api/teacher/message — Stub Replaced with Real Inbox Delivery

**Problem:** `sendTeacherMessage()` in `ensemble_room.html` POSTed to `/api/teacher/message`,
which was a 4-line stub returning ``{"ok": True}`` without persisting anything. Teacher messages
vanished into the void — students never received them and unread badges never lit up.

**Fix (`vessel_engine/routes.py`):**
- Replaced stub with full 77-line implementation.
- Resolves each target UUID: class UUIDs expand to all enrolled students via
  ``{p}_enrollments JOIN {p}_clients``; individual UUIDs resolve 1:1.
- Deduplicates recipients via ``set[str]`` — no one gets the same message twice.
- Calls ``send_inbox_message()`` for every unique recipient, writing rows to
  ``{p}_inbox`` with ``is_read = 0`` (unread badge lights up).
- Returns ``{ok, sent, targets, message}`` so the JS toast shows real delivery counts.
- Added ``fetch_all`` and ``current_app`` to top-level imports to support the new code.

## 2. Scraper — Auto-Generate Volunteer Shift Slots

**Problem:** ``scripts/scrape_bigyes.py`` inserted shows via raw SQL but never created
``{p}_volunteer_shifts`` rows. ``create_show()`` in ``db_helpers.py`` auto-generates the 4
standard slots (Door ×1, Bar ×2, House Manager ×1), but the scraper bypassed it entirely.
The volunteer panel showed "No shifts" for every show on production because zero slots existed.

**Fix (`scripts/scrape_bigyes.py`):**
- New function ``_backfill_shift_slots(db, prefix)`` — idempotent; detects shows with zero
  slots via ``LEFT JOIN {p}_volunteer_shifts WHERE vs.id IS NULL`` and creates the 4 standard
  slots. Called at the top of every ``scrape_shows()`` invocation, so pre-existing production
  shows are fixed on the next scraper run.
- New scraped shows now auto-generate the 4 slots inline after the ``INSERT INTO {p}_shows``
  statement.
- ``_ensure_soft_delete_cols(db, table_name)`` — idempotent ``ALTER TABLE`` migration that
  adds ``deleted_at`` and ``restorable_until`` TIMESTAMP columns to ``{p}_classes``. Called
  before ``scrape_classes()``'s UPDATE statement which references those columns. Production
  DBs predate soft-delete and would crash with ``OperationalError: no such column: deleted_at``
  without this guard.

## Summary of Modified Files (2026-06-05 session)

| File | Change |
|---|---|
| `vessel_engine/routes.py` | Replaced `/api/teacher/message` stub with full inbox delivery; added `fetch_all` + `current_app` imports |
| `scripts/scrape_bigyes.py` | Added `_backfill_shift_slots()` + `_ensure_soft_delete_cols()`; auto-generate 4 slots per new show; idempotent backfill for existing shows |
| `CHANGELOG.md` | Added [0.6.0] entry documenting all three fixes |
| `instances/bigyes/bigyes-changelog.md` | Added [1.1.0] entry documenting ensemble room messaging + scraper fixes |

================================================================================

## Vessel Activity Log — Audit System (2026-06-08)

### Overview
Each vessel DB contains a `{prefix}_activity_log` table recording every meaningful
write action inside the vessel. Created by `migrate_activity_log_all_vessels()` at
startup from `create_app()` — idempotent on every cold start.

### Schema
```sql
CREATE TABLE {prefix}_activity_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    actor_name  TEXT,
    actor_role  TEXT,
    action      TEXT NOT NULL,   -- snake_case verb (see catalogue below)
    detail      TEXT,            -- human-readable context; NO private message bodies
    ip_address  TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
);
```

### Logged Action Catalogue
| Action | Trigger |
|---|---|
| `login` | Successful vessel login |
| `show_created` | New show added |
| `show_deleted` | Show soft-deleted |
| `person_created` | New person/member added |
| `person_updated` | Profile fields changed |
| `person_role_changed` | Identity type reassigned |
| `person_active_changed` | Member activated or deactivated |
| `class_created` | New class added |
| `class_enrolled` | Member enrolled in class |
| `class_deleted` | Class archived |
| `class_unenrolled` | Member removed from class |
| `comms_blast_sent` | Bulk message sent to a group |
| `attendance_marked` | Attendance recorded for a session |
| `challenge_posted` | Teacher posted a challenge |
| `challenge_accepted` | Student accepted a challenge |
| `challenge_submitted` | Student submitted a response |
| `challenge_resolved` | Teacher resolved/graded a challenge |
| `message_sent` | Direct message sent by a member |
| `admin_message_sent` | Stage manager sent a message via admin panel |

### Key Implementation Notes
- **`log_action()`** — non-blocking; exceptions swallowed so logging never disrupts
  the user action. Uses `_db(tenant)` for the tenant connection and `_p(tenant)` for prefix.
- **`_p(tenant)`** — returns `tenant.get('arcana_tier')`, which stores the schema prefix
  (e.g. `'by'`, `'dd'`). The DB column is `arcana_tier`; do not reference `schema_prefix`
  as a column name — it does not exist in the `vessels` table.
- **UI**: `/backstage/activity-log` — filterable table with right-slide detail drawer.

### Bug Fixed (2026-06-08)
`migrate_activity_log_all_vessels()` queried `SELECT vessel_slug, schema_prefix FROM vessels`
but the column is named `arcana_tier`. Threw `OperationalError`, fell to `vessels=[]`, never
created tables in production. Every `log_action()` call silently failed. Fixed: query now
uses `arcana_tier`. On next deploy, startup migration auto-creates tables on all vessel DBs.

## Summary of Modified Files (2026-06-08 session)

| File | Change |
|---|---|
| `db_init.py` | `migrate_activity_log_all_vessels`: `schema_prefix` → `arcana_tier` in SELECT |
| `vessel_engine/db_helpers.py` | `_p()`: dead `tenant['schema_prefix']` hard key → safe `.get()` |

================================================================================
