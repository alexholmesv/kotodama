"""
Initialize platform database schema and seed the KamiSama root account.
Run once before first launch: python db_init.py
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
"""


def get_tenant_schema(prefix: str) -> str:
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


def migrate_activity_log_all_vessels():
    """Create the {prefix}_activity_log table on every existing vessel DB.

    Idempotent — CREATE TABLE IF NOT EXISTS and CREATE INDEX IF NOT EXISTS are
    safe to run on already-migrated databases.  Called from create_app() on
    every cold start so production DBs that predate the activity log feature
    are brought in sync automatically without manual intervention.

    Returns:
        None
    """
    from database import open_tenant_db
    vessels_db = open_platform_db()
    try:
        vessels = vessels_db.execute("SELECT vessel_slug, schema_prefix FROM vessels").fetchall()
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
    """Add reset_token and reset_token_expiry columns to an existing persons table.

    Idempotent — uses ALTER TABLE only when the column is absent, so it is safe
    to run against an already-migrated database.  Call this from create_app()
    or via `python db_init.py --migrate` to bring live databases in sync with
    the updated PLATFORM_SCHEMA without a full reinitialisation.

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


def _ensure_secret_runes():
    """Auto-generate KOTODAMA_SECRET_RUNES into .env if missing."""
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


def init_platform_db():
    _ensure_secret_runes()

    db = open_platform_db()
    db.executescript(PLATFORM_SCHEMA)
    db.commit()
    print(f"[db_init] Platform schema (Sacred Vernacular) applied to: {os.environ.get('PLATFORM_DB_PATH', 'kotodama.db')}")

    _seed_kamisama(db)
    db.close()


def _seed_kamisama(db: sqlite3.Connection):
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
    """Initialize an isolated SQLite DB for a new tenant vessel."""
    db = open_tenant_db(slug)
    db.executescript(get_tenant_schema(prefix))
    db.commit()
    db.close()
    instances_dir = os.environ.get('INSTANCES_DIR', 'instances')
    print(f"[db_init] Tenant DB initialized: {instances_dir}/{slug}/{slug}.db (prefix: {prefix})")


if __name__ == '__main__':
    init_platform_db()
    print("[db_init] Platform initialization complete. Ready to run: python app.py")
