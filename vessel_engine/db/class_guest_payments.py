"""vessel_engine/db/class_guest_payments.py — guest seats: who brought them, and what they paid (owner, 2026-11-11).

A member who signs up on Meetup with "+N" books N guest seats. Rules (owner's decisions):
  * a guest seat costs the same as a member seat (the class fee);
  * guests pay separately at the door, so their money never touches the member's own balance;
  * the member and their guests have separate Free toggles;
  * the ledger shows member money and guest money as separate lines (payments rows with kind='guest').
Rows live in {p}_class_payments (kind='guest', client_id = the host member, seats = seats covered).
"""
from vessel_engine.db import meetup_attendees
from vessel_engine.db.class_payments import KIND_GUEST, ensure_schema


def booked_seats(db, p: str, class_id: str, session_date: str) -> dict:
    """host client_id -> guest seats booked for this session (from the Meetup sign-ups)."""
    meetup_attendees.ensure_schema(db, p)
    return {r["client_id"]: r["n"] for r in db.execute(
        f"SELECT client_id, SUM(guests) AS n FROM {p}_session_attendees "
        f"WHERE class_id = ? AND session_date = ? AND client_id IS NOT NULL GROUP BY client_id HAVING n > 0",
        (class_id, session_date))}


def session_guests(db, p: str, class_id: str, session_date: str, fee: float) -> dict:
    """host client_id -> {seats, comp_seats, paid, due, payments:[...]} for one session.

    due = (seats - comp_seats) x fee - paid, never below 0.
    """
    ensure_schema(db, p)
    out = {cid: {"seats": n, "comp_seats": 0, "paid": 0.0, "payments": []}
           for cid, n in booked_seats(db, p, class_id, session_date).items()}
    for r in db.execute(
            f"SELECT id, client_id, amount, seats, is_comp, paid_on, note FROM {p}_class_payments "
            f"WHERE class_id = ? AND session_date = ? AND kind = ? ORDER BY paid_on, created_at",
            (class_id, session_date, KIND_GUEST)):
        e = out.setdefault(r["client_id"], {"seats": 0, "comp_seats": 0, "paid": 0.0, "payments": []})
        if r["is_comp"]:
            e["comp_seats"] += r["seats"] or 0
        else:
            e["paid"] += r["amount"] or 0.0
        e["payments"].append({"id": r["id"], "amount": r["amount"], "seats": r["seats"],
                              "is_comp": bool(r["is_comp"]), "paid_on": r["paid_on"], "note": r["note"] or ""})
    for e in out.values():
        billable = max(e["seats"] - e["comp_seats"], 0)
        e["due"] = max(billable * (fee or 0.0) - e["paid"], 0.0)
    return out


def guest_seat_check(db, p: str, class_id: str, session_date: str, client_id: str, seats: int) -> str:
    """'' when the member really booked at least `seats` guest seats; otherwise a plain-language error."""
    booked = booked_seats(db, p, class_id, session_date).get(client_id, 0)
    if booked <= 0:
        return "This member has no guest seats booked for that session."
    if seats > booked:
        return f"Only {booked} guest seat(s) are booked for that session."
    return ""
