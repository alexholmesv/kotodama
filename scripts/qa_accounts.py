"""Tagged QA accounts for browser checks (pairs with the local-only /dev-login route).

    python scripts/qa_accounts.py create    # zz-qa-teacher / s1 / s2 / owner (+ enrolments for the students)
    python scripts/qa_accounts.py cleanup   # delete every zz-qa- row and ZZ QA challenge, by ID

Only rows tagged zz-qa- (emails) or 'ZZ QA' (challenge titles) are ever touched. Local dev databases only.
Start the server with:  KOTODAMA_DEV_LOGIN=1 python app.py   then open
http://improvazilla.localhost:5004/dev-login?email=zz-qa-teacher@example.com&next=/ensemble-room
"""
import os
import sqlite3
import sys
import uuid

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
VESSEL = 'improvazilla'
TAG = 'zz-qa-%'
ACCOUNTS = (('teacher', 'ZZ QA Teacher', 'teacher'), ('s1', 'ZZ QA Student One', 'student'),
            ('s2', 'ZZ QA Student Two', 'student'), ('owner', 'ZZ QA Owner', 'owner'))


def _dbs():
    plat = sqlite3.connect(os.path.join(ROOT, 'kotodama.db'))
    ves = sqlite3.connect(os.path.join(ROOT, 'instances', VESSEL, f'{VESSEL}.db'))
    return plat, ves


def create():
    plat, ves = _dbs()
    class_id = ves.execute(f"SELECT id FROM {VESSEL}_classes ORDER BY id LIMIT 1").fetchone()
    for tag, name, role in ACCOUNTS:
        email = f'zz-qa-{tag}@example.com'
        if plat.execute("SELECT 1 FROM persons WHERE email = ?", (email,)).fetchone():
            print('exists', email)
            continue
        pid, cid = str(uuid.uuid4()), str(uuid.uuid4())
        plat.execute("INSERT INTO persons(id,email,password_hash,full_name,role) VALUES(?,?,?,?, 'tenant_user')",
                     (pid, email, '!unusable-qa', name))
        plat.execute("INSERT INTO identities(id,person_id,tenant_slug,identity_type,is_owner,can_view_finances) VALUES(?,?,?,?,?,?)",
                     (str(uuid.uuid4()), pid, VESSEL, role, int(role == 'owner'), int(role == 'owner')))
        ves.execute(f"INSERT INTO {VESSEL}_clients(id,full_name,email,identity,role_type,is_active) VALUES(?,?,?,?,?,1)",
                    (cid, name, email, role, 'Patron' if role == 'student' else 'Company_Player'))
        if role == 'student' and class_id:
            ves.execute(f"INSERT INTO {VESSEL}_enrollments(id,client_id,class_id) VALUES(?,?,?)",
                        (str(uuid.uuid4()), cid, class_id[0]))
        print('created', email)
    plat.commit()
    ves.commit()


def cleanup():
    plat, ves = _dbs()
    p = VESSEL + '_'

    def ids(db, sql, args=()):
        return [r[0] for r in db.execute(sql, args)]

    def delete(db, table, col, values):
        db.executemany(f"DELETE FROM {table} WHERE {col} = ?", [(v,) for v in values])
        print(f'  {table}: {len(values)}')

    persons = ids(plat, "SELECT id FROM persons WHERE email LIKE ?", (TAG,))
    idents = ids(plat, f"SELECT id FROM identities WHERE person_id IN ({','.join('?' * len(persons))})", persons) if persons else []
    clients = ids(ves, f"SELECT id FROM {p}clients WHERE email LIKE ?", (TAG,))
    enrol = ids(ves, f"SELECT id FROM {p}enrollments WHERE client_id IN ({','.join('?' * len(clients))})", clients) if clients else []
    chs = ids(ves, f"SELECT id FROM {p}challenges WHERE title LIKE 'ZZ QA%'")
    for t in ('challenge_ratings', 'challenge_responses', 'challenge_acceptances'):
        delete(ves, p + t, 'id', [i for c in chs for i in ids(ves, f"SELECT id FROM {p}{t} WHERE challenge_id = ?", (c,))])
    try:
        delete(ves, p + 'challenge_winners', 'rowid',
               [i for c in chs for i in ids(ves, f"SELECT rowid FROM {p}challenge_winners WHERE challenge_id = ?", (c,))])
    except sqlite3.OperationalError:
        pass  # table appears with the first resolved challenge
    delete(ves, p + 'trophies', 'id', ids(ves, f"SELECT id FROM {p}trophies WHERE client_email LIKE ?", (TAG,)))
    delete(ves, p + 'activity_log', 'id', ids(ves, f"SELECT id FROM {p}activity_log WHERE actor_email LIKE ?", (TAG,)))
    try:  # payments recorded for the tagged students during Finances checks
        delete(ves, p + 'class_payments', 'id', [i for c in clients for i in ids(ves, f"SELECT id FROM {p}class_payments WHERE client_id = ?", (c,))])
    except sqlite3.OperationalError:
        pass  # table appears with the first payment
    delete(ves, p + 'challenges', 'id', chs)
    delete(ves, p + 'enrollments', 'id', enrol)
    delete(ves, p + 'clients', 'id', clients)
    delete(plat, 'identities', 'id', idents)
    delete(plat, 'persons', 'id', persons)
    plat.commit()
    ves.commit()


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'create':
        create()
    elif cmd == 'cleanup':
        cleanup()
    else:
        sys.exit(__doc__)
