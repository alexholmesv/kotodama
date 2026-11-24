"""vessel_engine/db/class_payments.py — who paid what, per student per session (owner, 2026-11-09).

One payment row = money (or a comp) for one student at one class session. Owed is derived:
  owed    = class fee x sessions the student actually attended (present/late), minus comped sessions
  paid    = sum of non-comp payment amounts
  balance = owed - paid   (> 0 means they owe; < 0 means they are ahead)
Meetup sets the class fee (stored as text like "¥3,000"); `parse_fee` turns it into a number.

Also here: rule-based churn flags built from the same attendance rows (no scoring model — each flag is
a plain sentence the admin can act on).
"""
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from vessel_engine.db._helpers import _db, _p
from vessel_engine.db.staff_exempt import exempt_client_ids

KIND_MEMBER, KIND_GUEST = "member", "guest"
LAPSED_DAYS = 21   # owner chose tighter rules 2026-11-09 (was 30 / 3)
STREAK = 2


def parse_fee(raw) -> float:
    """'¥3,000' -> 3000.0; blank/unparseable -> 0.0."""
    cleaned = re.sub(r"[^0-9.]", "", str(raw or ""))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def ensure_schema(db, p: str) -> None:
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_class_payments ("
               "id TEXT PRIMARY KEY, class_id TEXT NOT NULL, session_date TEXT NOT NULL, "
               "client_id TEXT NOT NULL, amount REAL NOT NULL DEFAULT 0, paid_on TEXT, note TEXT, "
               "is_comp INTEGER NOT NULL DEFAULT 0, created_by TEXT, created_at TEXT)")
    db.execute(f"CREATE TABLE IF NOT EXISTS {p}_session_finance ("
               "class_id TEXT NOT NULL, session_date TEXT NOT NULL, manual_revenue REAL, expenses REAL NOT NULL DEFAULT 0, "
               "expense_note TEXT, updated_by TEXT, updated_at TEXT, PRIMARY KEY (class_id, session_date))")
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({p}_class_payments)")}
    if "kind" not in cols:     # 'member' = the person's own seat; 'guest' = seats they brought (paid at the door)
        db.execute(f"ALTER TABLE {p}_class_payments ADD COLUMN kind TEXT NOT NULL DEFAULT 'member'")
    if "seats" not in cols:    # guest rows: how many guest seats this payment / comp covers
        db.execute(f"ALTER TABLE {p}_class_payments ADD COLUMN seats INTEGER NOT NULL DEFAULT 1")
    db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_cpay_client ON {p}_class_payments(client_id)")
    db.execute(f"CREATE INDEX IF NOT EXISTS idx_{p}_cpay_session ON {p}_class_payments(class_id, session_date)")


def _clean(amount, paid_on, is_comp) -> tuple[float, str, int]:
    comp = 1 if is_comp else 0
    try:
        amt = float(amount or 0)
    except (TypeError, ValueError):
        raise ValueError("Amount must be a number.")
    if amt < 0:
        raise ValueError("Amount can't be negative.")
    if not comp and amt <= 0:
        raise ValueError("Enter an amount, or mark it as comped.")
    day = (paid_on or "").strip() or date.today().isoformat()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day):
        raise ValueError("Date must be YYYY-MM-DD.")
    return (0.0 if comp else amt), day, comp


def add_payment(db, p: str, class_id: str, session_date: str, client_id: str, amount, paid_on=None,
                note: str = "", is_comp: bool = False, created_by: str = "",
                kind: str = KIND_MEMBER, seats: int = 1) -> str:
    """Record money (or a comp) for one session. kind='guest' = guest seats the member brought (client_id is
    the host member); they pay separately and never touch the member's balance."""
    ensure_schema(db, p)
    if kind not in (KIND_MEMBER, KIND_GUEST):
        raise ValueError("Unknown payment kind.")
    amt, day, comp = _clean(amount, paid_on, is_comp)
    seat_count = max(int(seats or 1), 1) if kind == KIND_GUEST else 1
    pid = f"pay_{uuid.uuid4().hex[:10]}"
    db.execute(f"INSERT INTO {p}_class_payments (id, class_id, session_date, client_id, amount, paid_on, "
               f"note, is_comp, created_by, created_at, kind, seats) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (pid, class_id, session_date, client_id, amt, day, (note or "").strip()[:300], comp,
                created_by, datetime.now(timezone.utc).isoformat(timespec="seconds"), kind, seat_count))
    db.commit()
    return pid


def get_payment(db, p: str, payment_id: str) -> dict | None:
    ensure_schema(db, p)
    row = db.execute(f"SELECT * FROM {p}_class_payments WHERE id = ?", (payment_id,)).fetchone()
    return dict(row) if row else None


def update_payment(db, p: str, payment_id: str, amount, paid_on, note: str, is_comp: bool) -> None:
    amt, day, comp = _clean(amount, paid_on, is_comp)
    db.execute(f"UPDATE {p}_class_payments SET amount = ?, paid_on = ?, note = ?, is_comp = ? WHERE id = ?",
               (amt, day, (note or "").strip()[:300], comp, payment_id))
    db.commit()


def delete_payment(db, p: str, payment_id: str) -> None:
    ensure_schema(db, p)
    db.execute(f"DELETE FROM {p}_class_payments WHERE id = ?", (payment_id,))
    db.commit()


def session_payments(db, p: str, class_id: str, session_date: str) -> dict:
    """client_id -> {paid, comp, payments:[...]} for one class session."""
    ensure_schema(db, p)
    out: dict = {}
    for r in db.execute(f"SELECT id, client_id, amount, paid_on, note, is_comp FROM {p}_class_payments "
                        f"WHERE class_id = ? AND session_date = ? AND kind = 'member' ORDER BY paid_on, created_at",
                        (class_id, session_date)):
        e = out.setdefault(r["client_id"], {"paid": 0.0, "comp": False, "payments": []})
        e["paid"] += r["amount"] or 0
        e["comp"] = e["comp"] or bool(r["is_comp"])
        e["payments"].append({"id": r["id"], "amount": r["amount"], "paid_on": r["paid_on"],
                              "note": r["note"] or "", "is_comp": bool(r["is_comp"])})
    return out


def _money(v, label):
    """Blank -> None; otherwise a non-negative number."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a number.")
    if n < 0:
        raise ValueError(f"{label} can't be negative.")
    return n


def set_session_finance(db, p: str, class_id: str, session_date: str, manual_revenue, expenses,
                        expense_note: str = "", updated_by: str = "") -> None:
    """Admin override for one session: total takings (blank = use the per-student payments) + expenses."""
    ensure_schema(db, p)
    rev, exp = _money(manual_revenue, "Takings"), _money(expenses, "Expenses")
    db.execute(f"INSERT INTO {p}_session_finance (class_id, session_date, manual_revenue, expenses, expense_note, "
               f"updated_by, updated_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT(class_id, session_date) DO UPDATE SET "
               f"manual_revenue = excluded.manual_revenue, expenses = excluded.expenses, "
               f"expense_note = excluded.expense_note, updated_by = excluded.updated_by, updated_at = excluded.updated_at",
               (class_id, session_date, rev, exp or 0.0, (expense_note or "").strip()[:300], updated_by,
                datetime.now(timezone.utc).isoformat(timespec="seconds")))
    db.commit()


def delete_session_finance(db, p: str, class_id: str, session_date: str) -> bool:
    """Remove the manual takings/expenses entry for one session. True if a row existed."""
    ensure_schema(db, p)
    cur = db.execute(f"DELETE FROM {p}_session_finance WHERE class_id = ? AND session_date = ?", (class_id, session_date))
    db.commit()
    return cur.rowcount > 0


def session_finance(db, p: str, class_id: str, session_date: str) -> dict:
    """{manual_revenue|None, expenses, expense_note, payments_total, revenue}. revenue = manual if set, else payments."""
    ensure_schema(db, p)
    row = db.execute(f"SELECT manual_revenue, expenses, expense_note FROM {p}_session_finance "
                     f"WHERE class_id = ? AND session_date = ?", (class_id, session_date)).fetchone()
    split = {r["kind"]: r["s"] or 0.0 for r in db.execute(
        f"SELECT kind, SUM(amount) AS s FROM {p}_class_payments WHERE class_id = ? AND session_date = ? "
        f"AND is_comp = 0 GROUP BY kind", (class_id, session_date))}
    member, guest = split.get(KIND_MEMBER, 0.0), split.get(KIND_GUEST, 0.0)
    paid = member + guest
    manual = row["manual_revenue"] if row else None
    return {"manual_revenue": manual, "expenses": (row["expenses"] if row else 0.0) or 0.0,
            "expense_note": (row["expense_note"] if row else "") or "", "payments_total": paid,
            "member_total": member, "guest_total": guest,
            "revenue": manual if manual is not None else paid}


def _class_totals(db, p: str) -> dict:
    """class_id -> {revenue, expenses}: per session the manual takings win over summed payments."""
    ensure_schema(db, p)
    per: dict = {}
    for r in db.execute(f"SELECT class_id, session_date, SUM(amount) AS s FROM {p}_class_payments "
                        f"WHERE is_comp = 0 GROUP BY class_id, session_date"):
        per[(r["class_id"], r["session_date"])] = {"rev": r["s"] or 0.0, "exp": 0.0}
    for r in db.execute(f"SELECT class_id, session_date, manual_revenue, expenses FROM {p}_session_finance"):
        e = per.setdefault((r["class_id"], r["session_date"]), {"rev": 0.0, "exp": 0.0})
        if r["manual_revenue"] is not None:
            e["rev"] = r["manual_revenue"]
        e["exp"] = r["expenses"] or 0.0
    out: dict = {}
    for (cid, _d), e in per.items():
        o = out.setdefault(cid, {"revenue": 0.0, "expenses": 0.0})
        o["revenue"] += e["rev"]; o["expenses"] += e["exp"]
    return out


def expenses_by_class(tenant: dict) -> dict:
    p, db = _p(tenant), _db(tenant)
    return {k: v["expenses"] for k, v in _class_totals(db, p).items()}


def _attended(db, p: str) -> list:
    """Distinct (client, class, day) the student was present/late, joined with the class fee."""
    cols = {r["name"] for r in db.execute(f"PRAGMA table_info({p}_attendance)")}
    day = "COALESCE(a.session_date, date(a.checked_in_at))" if "session_date" in cols else "date(a.checked_in_at)"
    return db.execute(
        f"SELECT DISTINCT a.client_id AS client_id, a.class_id AS class_id, {day} AS day, cl.fee AS fee "
        f"FROM {p}_attendance a LEFT JOIN {p}_classes cl ON cl.id = a.class_id "
        f"WHERE a.notes IN ('present','late') AND a.class_id IS NOT NULL AND a.class_id != ''").fetchall()


def balances(tenant: dict) -> dict:
    """client_id -> {paid, owed, balance}. Students with no attendance and no payments are absent."""
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    comped = {(r["client_id"], r["class_id"], r["session_date"]) for r in
              db.execute(f"SELECT client_id, class_id, session_date FROM {p}_class_payments WHERE is_comp = 1 AND kind = 'member'")}
    exempt = exempt_client_ids(tenant)   # Stage Managers / owners: own seat is always free
    out: dict = {}
    for r in _attended(db, p):
        e = out.setdefault(r["client_id"], {"paid": 0.0, "owed": 0.0})
        if r["client_id"] in exempt:
            e["exempt"] = True
        elif (r["client_id"], r["class_id"], r["day"]) not in comped:
            e["owed"] += parse_fee(r["fee"])
    for r in db.execute(f"SELECT client_id, COUNT(DISTINCT class_id || session_date) AS n FROM {p}_class_payments "
                        f"WHERE is_comp = 1 AND kind = 'member' GROUP BY client_id"):
        out.setdefault(r["client_id"], {"paid": 0.0, "owed": 0.0})["free"] = r["n"] or 0
    for r in db.execute(f"SELECT client_id, SUM(amount) AS s FROM {p}_class_payments WHERE is_comp = 0 "
                        f"AND kind = 'member' GROUP BY client_id"):
        out.setdefault(r["client_id"], {"paid": 0.0, "owed": 0.0})["paid"] = r["s"] or 0.0
    for e in out.values():
        e["balance"] = e["owed"] - e["paid"]
        e.setdefault("free", 0)
    return out


def student_history(tenant: dict, client_id: str) -> dict:
    """One student's balance plus their payments (newest first), for their profile / the admin edit panel."""
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    b = balances(tenant).get(client_id, {"paid": 0.0, "owed": 0.0, "balance": 0.0})
    rows = [dict(r) for r in db.execute(
        f"SELECT pay.session_date, pay.amount, pay.paid_on, pay.note, pay.is_comp, pay.kind, pay.seats, cl.name AS class_name "
        f"FROM {p}_class_payments pay LEFT JOIN {p}_classes cl ON cl.id = pay.class_id "
        f"WHERE pay.client_id = ? ORDER BY pay.paid_on DESC, pay.created_at DESC", (client_id,))]
    return {**b, "payments": rows}


def class_money(tenant: dict) -> dict:
    """class_id -> {revenue, expenses, net} for the Class Reports page."""
    p, db = _p(tenant), _db(tenant)
    return {k: {**v, "net": v["revenue"] - v["expenses"]} for k, v in _class_totals(db, p).items()}


def ledger_csv(tenant: dict) -> str:
    """Whole ledger as CSV text (payments, then session takings/expenses rows)."""
    import csv, io
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["type", "paid_on", "session_date", "class", "student", "amount", "comped", "note", "kind", "seats"])
    for r in db.execute(
            f"SELECT pay.paid_on, pay.session_date, cl.name AS class_name, c.full_name AS student, pay.amount, "
            f"pay.is_comp, pay.note, pay.kind, pay.seats FROM {p}_class_payments pay LEFT JOIN {p}_clients c ON c.id = pay.client_id "
            f"LEFT JOIN {p}_classes cl ON cl.id = pay.class_id ORDER BY pay.paid_on, pay.created_at"):
        w.writerow(["payment", r["paid_on"], r["session_date"], r["class_name"], r["student"], r["amount"],
                    "yes" if r["is_comp"] else "", r["note"] or "", r["kind"],
                    r["seats"] if r["kind"] == KIND_GUEST else ""])
    for r in db.execute(
            f"SELECT sf.session_date, cl.name AS class_name, sf.manual_revenue, sf.expenses, sf.expense_note "
            f"FROM {p}_session_finance sf LEFT JOIN {p}_classes cl ON cl.id = sf.class_id ORDER BY sf.session_date"):
        if r["manual_revenue"] is not None:
            w.writerow(["session_takings", "", r["session_date"], r["class_name"], "", r["manual_revenue"], "", "", "", ""])
        if r["expenses"]:
            w.writerow(["expense", "", r["session_date"], r["class_name"], "", r["expenses"], "", r["expense_note"] or "", "", ""])
    return out.getvalue()


def ledger(tenant: dict, limit: int = 200) -> list:
    """Recent payments, newest first, with student + class names (for the Finances tab)."""
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    return [dict(r) for r in db.execute(
        f"SELECT pay.id, pay.session_date, pay.amount, pay.paid_on, pay.note, pay.is_comp, pay.kind, pay.seats, "
        f"c.full_name AS student, cl.name AS class_name FROM {p}_class_payments pay "
        f"LEFT JOIN {p}_clients c ON c.id = pay.client_id LEFT JOIN {p}_classes cl ON cl.id = pay.class_id "
        f"ORDER BY pay.paid_on DESC, pay.created_at DESC LIMIT ?", (limit,))]


def collected_by_class(tenant: dict) -> dict:
    """class_id -> money collected (per session: the admin's manual takings if entered, else summed payments)."""
    p, db = _p(tenant), _db(tenant)
    return {k: v["revenue"] for k, v in _class_totals(db, p).items()}


def churn_risk(tenant: dict, today: date | None = None) -> dict:
    """Rule-based flags per student, plus a per-class rollup for marketing.

    Flags (plain language): lapsed (no attendance in LAPSED_DAYS days), streak (last STREAK marks all
    absent), slowing (last 30 days attended less than half of the 30 before), owes (balance > 0).
    Level: high = lapsed/streak plus at least one more flag, or streak+lapsed; medium = any flag.
    """
    today = today or date.today()
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    cols = {r["name"] for r in db.execute(f"PRAGMA table_info({p}_attendance)")}
    day = "COALESCE(a.session_date, date(a.checked_in_at))" if "session_date" in cols else "date(a.checked_in_at)"
    marks: dict = {}
    for r in db.execute(
            f"SELECT a.client_id, a.class_id, {day} AS day, a.notes AS status FROM {p}_attendance a "
            f"JOIN {p}_clients c ON c.id = a.client_id WHERE COALESCE(c.is_active, 1) = 1 "
            f"AND c.deleted_at IS NULL AND a.notes IN ('present','late','absent') ORDER BY day"
            if "deleted_at" in {x["name"] for x in db.execute(f"PRAGMA table_info({p}_clients)")} else
            f"SELECT a.client_id, a.class_id, {day} AS day, a.notes AS status FROM {p}_attendance a "
            f"JOIN {p}_clients c ON c.id = a.client_id WHERE a.notes IN ('present','late','absent') ORDER BY day"):
        if r["day"]:
            marks.setdefault(r["client_id"], []).append(r)
    names = {r["id"]: r["full_name"] for r in db.execute(f"SELECT id, full_name FROM {p}_clients")}
    bal = balances(tenant)
    d30, d60 = (today - timedelta(days=30)).isoformat(), (today - timedelta(days=60)).isoformat()
    students, by_class = [], {}
    for cid, rows in marks.items():
        present = [r for r in rows if r["status"] in ("present", "late")]
        if not present:
            continue
        last = present[-1]["day"]
        days_since = (today - date.fromisoformat(last)).days
        recent = sum(1 for r in present if r["day"] >= d30)
        prior = sum(1 for r in present if d60 <= r["day"] < d30)
        flags = []
        if days_since > LAPSED_DAYS:
            flags.append(f"No class in {days_since} days")
        if len(rows) >= STREAK and all(r["status"] == "absent" for r in rows[-STREAK:]):
            flags.append(f"Missed their last {STREAK} sessions")
        if prior >= 2 and recent * 2 < prior:
            flags.append(f"Attendance dropped ({prior} → {recent} in the last month)")
        b = bal.get(cid, {}).get("balance", 0)
        if b > 0:
            flags.append(f"Owes ¥{b:,.0f}")
        if not flags:
            continue
        attendance_flags = [f for f in flags if not f.startswith("Owes")]
        level = "high" if (len(attendance_flags) >= 2 or (attendance_flags and len(flags) >= 2)) else "medium"
        top_class = max({r["class_id"] for r in present}, key=lambda c: sum(1 for r in present if r["class_id"] == c))
        students.append({"client_id": cid, "name": names.get(cid) or "—", "last_attended": last,
                         "days_since": days_since, "flags": flags, "level": level, "class_id": top_class})
        by_class.setdefault(top_class, {"high": 0, "medium": 0})[level] += 1
    students.sort(key=lambda s: (s["level"] != "high", -s["days_since"]))
    class_names = {r["id"]: r["name"] for r in db.execute(f"SELECT id, name FROM {p}_classes")}
    rollup = sorted(({"class_id": k, "name": class_names.get(k) or "—", **v, "total": v["high"] + v["medium"]}
                     for k, v in by_class.items()), key=lambda x: -x["total"])
    return {"students": students, "by_class": rollup}


def sessions_summary(tenant: dict, date_from: str, date_to: str) -> list:
    """Per-class money rollup built from SESSIONS (owner, 2026-11-20: fees are paid per session, not per class).

    Covers every (class, day) with attendance, a payment or session finance inside [date_from, date_to].
    Per session: attended = distinct present/late students; free = staff seats + comped seats (owe nothing);
    guests = guest seats paid; expected = (attended - free) x class fee + guest seats x fee;
    collected = manual takings if entered, else summed payments (same rule as _class_totals);
    expenses = the admin's per-session expenses; net = collected - expenses.
    Returns [{class_id, title, fee, sessions:[...], attended, expected, collected, expenses, net}] sorted by title,
    each class's sessions newest first. Classes with no activity in the period are left out.
    """
    p, db = _p(tenant), _db(tenant)
    ensure_schema(db, p)
    exempt = exempt_client_ids(tenant)
    classes = {r["id"]: r for r in db.execute(f"SELECT id, name, fee FROM {p}_classes")}
    sess: dict = {}

    def _s(cid, day):
        return sess.setdefault((cid, day), {"attendees": set(), "comped": set(), "guests": 0,
                                            "paid": 0.0, "manual": None, "expenses": 0.0, "note": ""})

    for r in _attended(db, p):
        if date_from <= (r["day"] or "") <= date_to:
            _s(r["class_id"], r["day"])["attendees"].add(r["client_id"])
    for r in db.execute(f"SELECT class_id, session_date, client_id, amount, is_comp, kind, seats FROM {p}_class_payments "
                        f"WHERE session_date >= ? AND session_date <= ?", (date_from, date_to)):
        s = _s(r["class_id"], r["session_date"])
        if r["kind"] == "guest":
            if not r["is_comp"]:
                s["guests"] += r["seats"] or 1
        elif r["is_comp"]:
            s["comped"].add(r["client_id"])
        s["paid"] += 0.0 if r["is_comp"] else (r["amount"] or 0.0)
    for r in db.execute(f"SELECT class_id, session_date, manual_revenue, expenses, expense_note FROM {p}_session_finance "
                        f"WHERE session_date >= ? AND session_date <= ?", (date_from, date_to)):
        s = _s(r["class_id"], r["session_date"])
        s["manual"], s["expenses"], s["note"] = r["manual_revenue"], r["expenses"] or 0.0, r["expense_note"] or ""

    by_class: dict = {}
    for (cid, day), s in sess.items():
        cls = classes.get(cid)
        fee = parse_fee(cls["fee"] if cls else "")
        free = {c for c in s["attendees"] if c in exempt} | (s["comped"] & s["attendees"])
        payers = len(s["attendees"]) - len(free)
        expected = payers * fee + s["guests"] * fee
        collected = s["manual"] if s["manual"] is not None else s["paid"]
        row = {"date": day, "attended": len(s["attendees"]), "free": len(free), "guests": s["guests"],
               "fee": fee, "expected": expected, "collected": collected,
               "outstanding": expected - collected, "expenses": s["expenses"],
               "expense_note": s["note"], "net": collected - s["expenses"]}
        c = by_class.setdefault(cid, {"class_id": cid, "title": (cls["name"] if cls else "—"), "fee": fee,
                                      "sessions": [], "attended": 0, "expected": 0.0, "collected": 0.0,
                                      "expenses": 0.0, "net": 0.0})
        c["sessions"].append(row)
        for k in ("attended", "expected", "collected", "expenses", "net"):
            c[k] += row[k]
    out = sorted(by_class.values(), key=lambda c: c["title"].lower())
    for c in out:
        c["sessions"].sort(key=lambda r: r["date"], reverse=True)
        c["outstanding"] = c["expected"] - c["collected"]
    return out
