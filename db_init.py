"""Platform and tenant database initialization.

Idempotent schema setup, key generation, and root account seeding.
Run once before first launch: `python db_init.py` or call init_platform_db()
from app startup code.
"""
import os
import uuid
import sqlite3
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from database import open_platform_db, open_tenant_db


PLATFORM_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS vessels (
    id TEXT PRIMARY KEY,
    vessel_slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    subdomain TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    elemental_affinity TEXT NOT NULL,
    arcana_tier TEXT NOT NULL,
    instance_path TEXT NOT NULL,
    custom_domain TEXT,
    runes TEXT,
    suspension_reason TEXT,
    suspended_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS wealth_tapestry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vessel_slug TEXT,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('income', 'expense', 'adjustment')),
    amount REAL NOT NULL,
    description TEXT,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS platform_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    action TEXT NOT NULL,
    tenant_slug TEXT,
    details TEXT,
    ip_address TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS persons (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('kotodama_admin', 'tenant_admin', 'tenant_user')),
    is_active INTEGER NOT NULL DEFAULT 1,
    reset_token TEXT,              -- SHA-256 hex digest of the raw URL token
    reset_token_expiry TEXT,       -- ISO-8601 UTC timestamp; NULL when no active reset
    accessibility_mode TEXT NOT NULL DEFAULT 'standard'
        CHECK (accessibility_mode IN ('standard', 'nd')),  -- Phase 7: ND mode, per person
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS identities (
    id TEXT PRIMARY KEY,
    person_id TEXT NOT NULL REFERENCES persons(id),
    tenant_slug TEXT NOT NULL,
    identity_type TEXT NOT NULL,
    can_view_finances INTEGER NOT NULL DEFAULT 0,
    is_owner INTEGER NOT NULL DEFAULT 0,
    department TEXT,
    points INTEGER DEFAULT 0,
    bio TEXT,
    avatar TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(person_id, tenant_slug, identity_type)
);

-- Familiars (FAMILIARS.md, MASTER_PLAN.md Phase 6.5): independent webapp hosting,
-- deliberately NOT a Vessel — no runes, no arcana_tier, no module system. `slug` shares
-- one flat subdomain namespace with vessels.vessel_slug (see FAMILIARS.md §1.1), so
-- cross-table uniqueness is enforced in shared_backend/services/familiar_service.py,
-- not by a DB-level constraint spanning two tables (SQLite can't express that directly).
CREATE TABLE IF NOT EXISTS familiars (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    familiar_name TEXT NOT NULL,
    project_name TEXT NOT NULL,
    subdomain TEXT UNIQUE NOT NULL,
    folder_path TEXT NOT NULL,
    avatar_asset_path TEXT,
    avatar_generation_prompt TEXT,
    git_remote_url TEXT,
    custom_domain TEXT,        -- optional; exact Host-header match only, mirrors vessels.custom_domain
    health_status TEXT NOT NULL DEFAULT 'ok' CHECK (health_status IN ('ok', 'missing_folder')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
    last_health_check TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);
"""


# ── Tenant Schema Factory ───────────────────────────────────────────────────

def get_tenant_schema(prefix: str) -> str:
    """Generate tenant database schema for a specific vessel (parameterized by prefix).

    Args:
        prefix: table prefix (e.g. 'yes' for BigYes — tables named yes_clients, yes_shows, etc.)

    Returns:
        Multi-statement SQL CREATE TABLE script (idempotent)
    """
    return f"""
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS {prefix}_clients (
    id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    notes TEXT,
    trainer_id TEXT,
    identity TEXT DEFAULT 'student',
    role_type TEXT DEFAULT 'Patron',
    is_volunteer INTEGER DEFAULT 0,
    points INTEGER DEFAULT 0,
    bio TEXT,
    can_view_finances INTEGER DEFAULT 0,
    must_change_password INTEGER DEFAULT 0,
    password_change_requested INTEGER DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    sessions_purchased INTEGER DEFAULT 0,
    sessions_used INTEGER DEFAULT 0,
    payment_status TEXT DEFAULT 'pending',
    next_payment_due TEXT,
    monthly_fee REAL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_wealth_tapestry (
    id TEXT PRIMARY KEY,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('revenue', 'expense')),
    category TEXT NOT NULL CHECK (category IN ('subscription', 'one_time', 'inventory', 'overhead')),
    amount REAL NOT NULL,
    description TEXT,
    client_id TEXT REFERENCES {prefix}_clients(id),
    is_recurring INTEGER DEFAULT 0,
    recurring_interval TEXT DEFAULT NULL,   -- monthly / weekly / quarterly / yearly
    next_recurrence TEXT DEFAULT NULL,      -- ISO date for next auto-charge
    expense_category TEXT DEFAULT NULL,     -- rent / salary / utilities / equipment / marketing / other
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_classes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    instructor TEXT,
    trainer_id TEXT,
    schedule_day TEXT,
    schedule_time TEXT,
    fee TEXT,
    capacity INTEGER,
    class_color TEXT DEFAULT '#ea580c',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_attendance (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES {prefix}_clients(id),
    class_id TEXT REFERENCES {prefix}_classes(id),
    notes TEXT,
    checked_in_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_show_types (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL UNIQUE,
    poster_url TEXT,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_shows (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    day TEXT,
    time TEXT,
    show_type_id TEXT REFERENCES {prefix}_show_types(id),
    date TEXT,
    cost TEXT,
    capacity INTEGER DEFAULT 0,
    tickets_sold INTEGER DEFAULT 0,
    revenue_override REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_enrollments (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES {prefix}_clients(id),
    class_id TEXT NOT NULL REFERENCES {prefix}_classes(id),
    enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(client_id, class_id)
);

CREATE TABLE IF NOT EXISTS {prefix}_belt_promotions (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES {prefix}_clients(id),
    from_belt TEXT,
    to_belt TEXT NOT NULL,
    to_belt_color TEXT,
    to_belt_border TEXT,
    instructor TEXT,
    notes TEXT,
    promoted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_volunteer_shifts (
    id TEXT PRIMARY KEY,
    show_id TEXT NOT NULL REFERENCES {prefix}_shows(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    student_id TEXT REFERENCES {prefix}_clients(id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS {prefix}_show_cast (
    show_id TEXT NOT NULL REFERENCES {prefix}_shows(id) ON DELETE CASCADE,
    performer_id TEXT NOT NULL REFERENCES {prefix}_clients(id) ON DELETE CASCADE,
    PRIMARY KEY (show_id, performer_id)
);

CREATE TABLE IF NOT EXISTS {prefix}_member_payments (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES {prefix}_clients(id),
    amount REAL NOT NULL DEFAULT 0,
    sessions_purchased INTEGER DEFAULT 0,
    payment_date TEXT NOT NULL,
    payment_method TEXT DEFAULT 'cash',
    notes TEXT,
    status TEXT DEFAULT 'paid' CHECK (status IN ('paid', 'pending', 'overdue')),
    period_month INTEGER,
    period_year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Activity audit log: every meaningful write action taken inside the vessel.
-- Message BODY is intentionally excluded — only metadata (sender, recipient, type)
-- is stored to comply with GDPR data minimisation (Art. 5(1)(c)) and avoid
-- processing private communication content without explicit consent.
CREATE TABLE IF NOT EXISTS {prefix}_activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    actor_name  TEXT,
    actor_role  TEXT,
    action      TEXT NOT NULL,
    detail      TEXT,
    ip_address  TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
);
CREATE INDEX IF NOT EXISTS {prefix}_activity_log_actor ON {prefix}_activity_log(actor_email);
CREATE INDEX IF NOT EXISTS {prefix}_activity_log_ts    ON {prefix}_activity_log(created_at);
"""


# ── Idempotent Migrations ───────────────────────────────────────────────────

def migrate_activity_log_all_vessels():
    """Create activity_log table on all existing vessel databases.

    Idempotent (CREATE TABLE IF NOT EXISTS, CREATE INDEX IF NOT EXISTS).
    Called from create_app() on cold start so DBs that predate activity logging
    are brought in sync without manual intervention.

    Returns:
        None
    """
    from database import open_tenant_db
    vessels_db = open_platform_db()
    try:
        vessels = vessels_db.execute("SELECT vessel_slug, arcana_tier FROM vessels").fetchall()
    except Exception:
        vessels = []
    finally:
        vessels_db.close()

    for row in vessels:
        slug   = row[0]
        prefix = row[1]
        try:
            db = open_tenant_db(slug)
            db.executescript(f"""
CREATE TABLE IF NOT EXISTS {prefix}_activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    actor_name  TEXT,
    actor_role  TEXT,
    action      TEXT NOT NULL,
    detail      TEXT,
    ip_address  TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
);
CREATE INDEX IF NOT EXISTS {prefix}_activity_log_actor ON {prefix}_activity_log(actor_email);
CREATE INDEX IF NOT EXISTS {prefix}_activity_log_ts    ON {prefix}_activity_log(created_at);
""")
            db.close()
        except Exception as exc:
            print(f"[db_init] Warning: activity_log migration skipped for {slug}: {exc}")


def migrate_persons_reset_columns():
    """Add reset_token / reset_token_expiry columns to platform persons table.

    Idempotent (uses PRAGMA table_info before ALTER TABLE). Call from create_app()
    to bring existing databases in sync with PLATFORM_SCHEMA without reinitializing.

    Returns:
        None
    """
    db = open_platform_db()
    try:
        # SQLite exposes column info via PRAGMA table_info
        cols = {row[1] for row in db.execute("PRAGMA table_info(persons)")}
        if 'reset_token' not in cols:
            db.execute("ALTER TABLE persons ADD COLUMN reset_token TEXT")
            db.commit()
        if 'reset_token_expiry' not in cols:
            db.execute("ALTER TABLE persons ADD COLUMN reset_token_expiry TEXT")
            db.commit()
    finally:
        db.close()


def migrate_persons_accessibility_mode():
    """Add persons.accessibility_mode if missing (Phase 7.1 — neurodivergent mode).

    'standard' (default) or 'nd'. Lives on the platform `persons` table, not per vessel:
    it is a personal preference that follows the person into every vessel they belong to.
    Existing rows get 'standard'. Idempotent (PRAGMA table_info before ALTER TABLE).

    Returns:
        None
    """
    db = open_platform_db()
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(persons)").fetchall()}
        if 'accessibility_mode' not in columns:
            db.execute(
                "ALTER TABLE persons ADD COLUMN accessibility_mode TEXT NOT NULL "
                "DEFAULT 'standard' CHECK (accessibility_mode IN ('standard', 'nd'))"
            )
            db.commit()
    finally:
        db.close()


def migrate_familiars_table():
    """Create the familiars table on the platform DB if it doesn't already exist.

    Idempotent (CREATE TABLE IF NOT EXISTS). Called from create_app() on cold start so
    databases that predate Phase 6.5 (Familiars) get the table without reinitializing.
    Fresh installs already get it via PLATFORM_SCHEMA in init_platform_db() — this exists
    for the same reason migrate_activity_log_all_vessels() does: bringing an existing,
    already-running database in sync with a schema added after first launch.

    Returns:
        None
    """
    db = open_platform_db()
    try:
        db.executescript("""
CREATE TABLE IF NOT EXISTS familiars (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    familiar_name TEXT NOT NULL,
    project_name TEXT NOT NULL,
    subdomain TEXT UNIQUE NOT NULL,
    folder_path TEXT NOT NULL,
    avatar_asset_path TEXT,
    avatar_generation_prompt TEXT,
    git_remote_url TEXT,
    custom_domain TEXT,        -- optional; exact Host-header match only, mirrors vessels.custom_domain
    health_status TEXT NOT NULL DEFAULT 'ok' CHECK (health_status IN ('ok', 'missing_folder')),
    last_health_check TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);
""")
        db.commit()
    finally:
        db.close()


def migrate_familiars_status_column():
    """Add familiars.status if missing (bugfix: 2026-07-23 duplicate-Familiar report).

    A user reported a duplicated Familiar entry with no way to delete or deactivate
    it (MASTER_PLAN.md 6.5.7b). `status` ('active'/'suspended') is a new column
    distinct from `health_status` (folder existence): this one is a deliberate,
    reversible admin toggle, whereas health_status is a passive folder-existence
    check. SQLite has no "ADD COLUMN IF NOT EXISTS", so existence is checked via
    PRAGMA table_info first — running ALTER TABLE twice raises "duplicate column".

    Returns:
        None
    """
    db = open_platform_db()
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(familiars)").fetchall()}
        if 'status' not in columns:
            db.execute(
                "ALTER TABLE familiars ADD COLUMN status TEXT NOT NULL DEFAULT 'active' "
                "CHECK (status IN ('active', 'suspended'))"
            )
            db.commit()
    finally:
        db.close()


def migrate_familiars_git_remote_url():
    """Add familiars.git_remote_url if missing (2026-07-28 — production hosting gap).

    Familiars are plain, unlinked git repos (FAMILIARS.md §2) — Kotodama's own repo never
    tracks their contents, so there was previously no way for a Familiar's actual files to
    reach production at all (discovered when Caelorum's registry row and folder existed
    only in local dev, never in the production DB/disk). This column lets a Familiar
    optionally point at its own external git remote; shared_backend/services/
    familiar_sync_service.py clones/pulls it onto the persistent disk on boot. Nullable —
    Familiars with no remote (locally-scaffolded-only) are unaffected.

    Returns:
        None
    """
    db = open_platform_db()
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(familiars)").fetchall()}
        if 'git_remote_url' not in columns:
            db.execute("ALTER TABLE familiars ADD COLUMN git_remote_url TEXT")
            db.commit()
    finally:
        db.close()


def migrate_familiars_custom_domain_column():
    """Add familiars.custom_domain if missing (2026-08-26 — per-Familiar custom domain support).

    Mirrors vessels.custom_domain exactly (same column name, same exact-Host-header-match
    semantics — see resolve_tenant() in app.py and get_familiar_by_host() in
    familiar_service.py). Nullable and optional: a Familiar with no custom_domain set is
    unaffected and keeps resolving only at its own <slug>.<BASE_DOMAIN> subdomain.

    Uniqueness is NOT a DB constraint (SQLite can't express a UNIQUE spanning the
    `vessels` and `familiars` tables at once, same reasoning as `slug` — see
    is_slug_available()'s docstring) — enforced in application code instead, by
    is_custom_domain_available() in familiar_service.py, called from both create_familiar()
    and familiar_edit_service.update_familiar_custom_domain().

    Returns:
        None
    """
    db = open_platform_db()
    try:
        columns = {row[1] for row in db.execute("PRAGMA table_info(familiars)").fetchall()}
        if 'custom_domain' not in columns:
            db.execute("ALTER TABLE familiars ADD COLUMN custom_domain TEXT")
            db.commit()
    finally:
        db.close()


def _ensure_secret_runes():
    """Auto-generate KOTODAMA_SECRET_RUNES and write to .env if missing.

    Uses Fernet key generation (cryptography library). If .env doesn't exist,
    prints key to stdout for manual entry. Called from init_platform_db() before
    seeding KamiSama account.

    Returns:
        None
    """
    runes = os.environ.get('KOTODAMA_SECRET_RUNES', '').strip()
    if runes and runes != 'run_generate_keys_script':
        return

    from cryptography.fernet import Fernet
    new_key = Fernet.generate_key().decode()
    os.environ['KOTODAMA_SECRET_RUNES'] = new_key

    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_path):
        with open(env_path, 'r') as f:
            content = f.read()
        if 'KOTODAMA_SECRET_RUNES=' in content:
            lines = content.splitlines(keepends=True)
            for i, line in enumerate(lines):
                if line.startswith('KOTODAMA_SECRET_RUNES='):
                    lines[i] = f'KOTODAMA_SECRET_RUNES={new_key}\n'
            with open(env_path, 'w') as f:
                f.write(''.join(lines))
        else:
            with open(env_path, 'a') as f:
                f.write(f'\nKOTODAMA_SECRET_RUNES={new_key}\n')
        print(f"[db_init] Generated KOTODAMA_SECRET_RUNES and wrote to .env")
    else:
        print(f"[db_init] Generated KOTODAMA_SECRET_RUNES={new_key}")
        print("[db_init] WARNING: No .env file found. Set this value manually.")


# ── Initialization Entry Points ─────────────────────────────────────────────

def init_platform_db():
    """Initialize platform database schema and seed root (KamiSama) account.

    Creates vessels, wealth_tapestry, platform_audit_log, persons, identities tables.
    Generates encryption key if missing. Seeds KamiSama with default password
    (must be changed before production use).

    Returns:
        None
    """
    _ensure_secret_runes()

    db = open_platform_db()
    db.executescript(PLATFORM_SCHEMA)
    db.commit()
    print(f"[db_init] Platform schema (Sacred Vernacular) applied to: {os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')}")

    _seed_kamisama(db)
    db.close()


def _seed_kamisama(db: sqlite3.Connection):
    """Create root platform admin (KamiSama) account if it doesn't exist.

    Hashes password with bcrypt (12 rounds) and inserts into persons table.
    Idempotent (checks for existing email before inserting).

    Args:
        db: platform database connection (must be open)

    Returns:
        None
    """
    import bcrypt

    email = os.environ.get('KAMISAMA_EMAIL', 'kami@kotodama.local')
    password = os.environ.get('KAMISAMA_PASSWORD', 'K0t0d4m4_R00t!')

    existing = db.execute("SELECT id FROM persons WHERE email = ?", (email,)).fetchone()
    if existing:
        print(f"[db_init] KamiSama already seeded ({email}), skipping.")
        return

    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
    kami_id = str(uuid.uuid4())

    db.execute(
        "INSERT INTO persons (id, email, password_hash, full_name, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (kami_id, email, password_hash, 'KamiSama', 'kotodama_admin', 1, datetime.utcnow().isoformat())
    )
    db.commit()
    print(f"[db_init] KamiSama seeded — email: {email}")
    print("[db_init] IMPORTANT: Change KAMISAMA_PASSWORD in .env before any production use.")


def init_tenant_db(slug: str, prefix: str):
    """Initialize isolated database for a new tenant vessel.

    Creates all tables (clients, classes, shows, attendance, financial ledger, etc.)
    with table names prefixed by the vessel's table_prefix (e.g. yes_clients for BigYes).

    Args:
        slug: vessel slug (e.g. 'bigyes')
        prefix: table prefix (e.g. 'yes')

    Returns:
        None
    """
    db = open_tenant_db(slug)
    db.executescript(get_tenant_schema(prefix))
    db.commit()
    db.close()
    instances_dir = os.environ.get('INSTANCES_DIR', 'instances')
    print(f"[db_init] Tenant DB initialized: {instances_dir}/{slug}/{slug}.db (prefix: {prefix})")


if __name__ == '__main__':
    init_platform_db()
    print("[db_init] Platform initialization complete. Ready to run: python app.py")
