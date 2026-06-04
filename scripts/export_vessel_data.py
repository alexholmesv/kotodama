import os
import sys
import sqlite3
import argparse

def export_vessel(slug: str, output_path: str):
    db_path = 'kotodama.db'
    if not os.path.exists(db_path):
        print(f"Error: platform database '{db_path}' not found locally.")
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 1. Fetch vessel row
    vessel = cursor.execute("SELECT * FROM vessels WHERE vessel_slug = ?", (slug,)).fetchone()
    if not vessel:
        print(f"Error: Vessel with slug '{slug}' not found in platform database.")
        conn.close()
        sys.exit(1)

    # 2. Fetch identities for this vessel
    identities = cursor.execute("SELECT * FROM identities WHERE tenant_slug = ?", (slug,)).fetchall()
    person_ids = [ident['person_id'] for ident in identities]

    # 3. Fetch persons linked to these identities
    persons = []
    if person_ids:
        placeholders = ','.join('?' for _ in person_ids)
        persons = cursor.execute(
            f"SELECT * FROM persons WHERE id IN ({placeholders})", person_ids
        ).fetchall()

    conn.close()

    # Generate SQL statements
    sql_lines = []
    sql_lines.append("-- Kotodama Vessel Migration SQL")
    sql_lines.append(f"-- Generated for vessel: {slug}")
    sql_lines.append("PRAGMA foreign_keys = OFF; -- Disable temporarily during import\n")

    # Vessels table insert
    vessel_dict = dict(vessel)
    cols = ", ".join(vessel_dict.keys())
    vals = ", ".join("?" for _ in vessel_dict)
    # Convert query parameters to raw SQL literals safely
    sql_vals = []
    for val in vessel_dict.values():
        if val is None:
            sql_vals.append("NULL")
        elif isinstance(val, (int, float)):
            sql_vals.append(str(val))
        else:
            # Escape single quotes for SQL string literals
            escaped = str(val).replace("'", "''")
            sql_vals.append(f"'{escaped}'")
    
    sql_lines.append(f"INSERT OR REPLACE INTO vessels ({cols}) VALUES ({', '.join(sql_vals)});")

    # Persons table insert
    if persons:
        sql_lines.append("\n-- Persons associated with the vessel")
        for person in persons:
            p_dict = dict(person)
            cols = ", ".join(p_dict.keys())
            sql_vals = []
            for val in p_dict.values():
                if val is None:
                    sql_vals.append("NULL")
                elif isinstance(val, (int, float)):
                    sql_vals.append(str(val))
                else:
                    escaped = str(val).replace("'", "''")
                    sql_vals.append(f"'{escaped}'")
            sql_lines.append(f"INSERT OR REPLACE INTO persons ({cols}) VALUES ({', '.join(sql_vals)});")

    # Identities table insert
    if identities:
        sql_lines.append("\n-- Identities associated with the vessel")
        for ident in identities:
            i_dict = dict(ident)
            cols = ", ".join(i_dict.keys())
            sql_vals = []
            for val in i_dict.values():
                if val is None:
                    sql_vals.append("NULL")
                elif isinstance(val, (int, float)):
                    sql_vals.append(str(val))
                else:
                    escaped = str(val).replace("'", "''")
                    sql_vals.append(f"'{escaped}'")
            sql_lines.append(f"INSERT OR REPLACE INTO identities ({cols}) VALUES ({', '.join(sql_vals)});")

    sql_lines.append("\nPRAGMA foreign_keys = ON;")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(sql_lines) + "\n")

    print(f"✓ Migration SQL exported to {output_path}")
    print(f"  Contains:")
    print(f"    - 1 vessel registry entry ({slug})")
    print(f"    - {len(persons)} user account(s)")
    print(f"    - {len(identities)} identity mapping(s)")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Export local platform records for a vessel.")
    parser.add_argument('--slug', required=True, help="Slug of the vessel to migrate (e.g. bigyes)")
    parser.add_argument('--output', default='migrate_vessel_platform.sql', help="Output SQL filename")
    args = parser.parse_args()

    export_vessel(args.slug, args.output)
