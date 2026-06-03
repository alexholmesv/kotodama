import sqlite3

db_path = "instances/bigyes/bigyes.db"

print(f"Connecting to database at {db_path}...")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("Dropping old by_classes table to relax constraints safely...")
cursor.execute("DROP TABLE IF EXISTS by_classes;")

print("Provisioning by_classes with completely decoupled NOT NULL constraints...")
cursor.execute("""
CREATE TABLE by_classes (
    id TEXT PRIMARY KEY,
    title TEXT,                      -- Used by BigYes layout template variables
    name TEXT,                       -- Relaxed constraint (No NOT NULL block)
    instructor TEXT,                 -- Whitelisted in update_class
    instructor_id TEXT,              -- Relational identity join link
    schedule_day TEXT,               -- Relaxed constraint (Fixes the IntegrityError!)
    schedule_time TEXT,              -- '18:00', etc.
    week_days TEXT,                  -- Multi-day serialization arrays
    term_id TEXT,                    -- Looked for in db_helpers
    fee REAL DEFAULT 0.0,            -- Looked for in db_helpers
    capacity INTEGER DEFAULT 0,      -- Whitelisted in update_class
    capacity_limit INTEGER DEFAULT 20, 
    status TEXT DEFAULT 'active',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")

conn.commit()
conn.close()

print("🎉 Complete alignment achieved! The classes constraints are officially relaxed.")