"""
Scrape barcelonaimprovgroup.com for classes and shows, then upsert into
the BigYes vessel database (instances/bigyes/bigyes.db).

Usage:
    python scripts/scrape_bigyes.py [--shows] [--classes] [--both]
    (default: --both)

Requires: requests, beautifulsoup4
"""

import os
import re
import sys
import uuid
import argparse
from datetime import datetime, date as _date
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

import sqlite3

SHOWS_URL   = "https://www.barcelonaimprovgroup.com/shows"
CLASSES_URL = "https://www.barcelonaimprovgroup.com/classes"


def _vessel_db_path(tenant=None):
    if tenant:
        instances_dir = os.environ.get("INSTANCES_DIR", "instances")
        slug = tenant.get("vessel_slug") or tenant.get("slug", "bigyes")
        return os.path.join(PROJECT_ROOT, instances_dir, slug, f"{slug}.db")
    return os.path.join(PROJECT_ROOT, "instances", "bigyes", "bigyes.db")


def _prefix(tenant=None):
    if tenant:
        return tenant.get("arcana_tier") or tenant.get("schema_prefix", "by")
    return "by"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def _db(tenant=None):
    conn = sqlite3.connect(_vessel_db_path(tenant))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _backfill_shift_slots(db, prefix: str) -> int:
    """Create default volunteer shift slots for shows that lack them.

    Shows created by earlier scraper runs (before the auto-slot fix) have zero
    entries in {prefix}_volunteer_shifts.  This idempotent backfill creates the
    four standard slots (Door, Bar×2, House Manager) for every show that has
    none, so volunteer assignment works immediately on production databases that
    were populated before the scraper was updated.

    Returns:
        Number of shows that received slots.
    """
    shows_without_slots = db.execute(
        f"SELECT s.id FROM {prefix}_shows s "
        f"LEFT JOIN {prefix}_volunteer_shifts vs ON vs.show_id = s.id "
        f"WHERE vs.id IS NULL"
    ).fetchall()

    for row in shows_without_slots:
        for role in ('Door', 'Bar', 'Bar', 'House Manager'):
            shift_id = f"vs_{uuid.uuid4().hex[:8]}"
            db.execute(
                f"INSERT INTO {prefix}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                (shift_id, row['id'], role)
            )

    count = len(shows_without_slots)
    if count:
        print(f"[shows] Backfilled slots for {count} pre-existing show(s)")
    return count


def _ensure_soft_delete_cols(db, table_name: str):
    """Idempotent migration: add deleted_at / restorable_until columns to a table.

    The scraper runs against vessel databases that may predate the soft-delete
    feature.  These columns are referenced directly in UPDATE statements below
    (scrape_classes), so we ensure they exist before any query touches them.

    SQLite does not support ``ADD COLUMN IF NOT EXISTS``, so we catch the
    OperationalError raised when the column already exists.
    """
    for col in ('deleted_at', 'restorable_until'):
        try:
            db.execute(f"ALTER TABLE {table_name} ADD COLUMN {col} TIMESTAMP")
        except sqlite3.OperationalError:
            pass  # column already present


# ── Date parsing ─────────────────────────────────────────────────────────────

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

def _parse_date(raw: str):
    if not raw:
        return None
    raw = raw.strip()
    # ISO: 2026-05-25
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # datetime attr: 2026-05-25T20:00:00
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})T", raw)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # "25 May 2026" or "May 25, 2026"
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", raw)
    if m:
        mon = _MONTHS.get(m.group(2)[:3].lower())
        if mon:
            return f"{m.group(3)}-{mon:02d}-{int(m.group(1)):02d}"
    m = re.search(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})", raw)
    if m:
        mon = _MONTHS.get(m.group(1)[:3].lower())
        if mon:
            return f"{m.group(3)}-{mon:02d}-{int(m.group(2)):02d}"
    return None


# ── Shows scraper ─────────────────────────────────────────────────────────────

def _extract_events(soup):
    events = []

    for item in soup.select("div.summary-item"):
        title_el = item.select_one(".summary-title a") or item.select_one(".summary-title")
        if not title_el:
            title_el = item.find(["h1", "h2", "h3"])
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if len(title) < 3:
            continue
        desc_el = item.select_one(".summary-excerpt") or item.find("p")
        description = desc_el.get_text(strip=True)[:400] if desc_el else None
        date_el = (
            item.select_one(".summary-metadata-item--date")
            or item.select_one("time")
            or item.find("time")
        )
        date_text = (
            date_el.get("datetime") or date_el.get_text(strip=True)
            if date_el else item.get_text(separator=" ", strip=True)[:200]
        )
        events.append({"title": title, "description": description, "date": date_text})

    if not events:
        for article in soup.select("article.eventlist-event"):
            title_el = (
                article.select_one(".eventlist-title a")
                or article.select_one(".eventlist-title")
            )
            if not title_el:
                title_el = article.find(["h1", "h2", "h3"])
            if not title_el:
                continue
            title = title_el.get_text(strip=True)
            if len(title) < 3:
                continue
            desc_el = article.select_one(".eventlist-description") or article.find("p")
            description = desc_el.get_text(strip=True)[:400] if desc_el else None
            date_el = (
                article.select_one(".eventlist-meta-date")
                or article.select_one(".event-date")
                or article.find("time")
            )
            date_text = (
                date_el.get("datetime") or date_el.get_text(strip=True)
                if date_el else article.get_text(separator=" ", strip=True)[:200]
            )
            events.append({"title": title, "description": description, "date": date_text})

    if not events:
        for article in soup.find_all(["article", "section"], limit=50):
            heading = article.find(["h1", "h2", "h3", "h4"])
            if not heading:
                continue
            title = heading.get_text(strip=True)
            if len(title) < 3:
                continue
            paras = article.find_all("p", limit=5)
            description = " ".join(p.get_text(strip=True) for p in paras)[:400] or None
            text = article.get_text(separator=" ", strip=True)
            events.append({"title": title, "description": description, "date": text[:200]})

    return events


def scrape_shows(tenant=None):
    import requests
    from bs4 import BeautifulSoup

    p = _prefix(tenant)
    print(f"[shows] Fetching {SHOWS_URL} …")
    try:
        resp = requests.get(SHOWS_URL, timeout=15, headers=HEADERS)
        resp.raise_for_status()
    except Exception as exc:
        print(f"[shows] ERROR: {exc}")
        return {"ok": False, "error": str(exc), "new_types": 0, "new_shows": 0}

    soup = BeautifulSoup(resp.text, "html.parser")
    events = _extract_events(soup)
    print(f"[shows] Extracted {len(events)} events from page")

    db = _db(tenant)
    _backfill_shift_slots(db, p)  # fix shows scraped before auto-slot generation
    new_types = new_shows = skipped = 0

    for event in events:
        title       = (event.get("title") or "").strip()
        description = (event.get("description") or "").strip() or None
        raw_date    = (event.get("date") or "").strip()

        if not title:
            continue

        existing_type = db.execute(
            f"SELECT id FROM {p}_show_types WHERE title = ?", (title,)
        ).fetchone()

        if existing_type:
            st_id = existing_type["id"]
        else:
            st_id = f"st_{uuid.uuid4().hex[:8]}"
            db.execute(
                f"INSERT INTO {p}_show_types (id, title, description, created_at) VALUES (?,?,?,?)",
                (st_id, title, description, datetime.utcnow().isoformat())
            )
            new_types += 1
            print(f"  [new type]  {title}")

        iso_date = _parse_date(raw_date)
        if iso_date:
            dup = db.execute(
                f"SELECT id FROM {p}_shows WHERE show_type_id = ? AND date = ?",
                (st_id, iso_date)
            ).fetchone()
            if dup:
                skipped += 1
                continue

            try:
                dt = _date.fromisoformat(iso_date)
                day = dt.strftime("%A")
                if day not in {"Friday", "Saturday", "Sunday"}:
                    day = "Friday"
            except ValueError:
                day = "Friday"

            show_id = f"sh_{uuid.uuid4().hex[:8]}"
            db.execute(
                f"INSERT INTO {p}_shows (id, title, day, time, show_type_id, date, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (show_id, title, day, "20:00", st_id, iso_date, datetime.utcnow().isoformat())
            )
            # Auto-generate default volunteer shift slots for this show
            # (Door ×1, Bar ×2, House Manager ×1).  Without these slots the
            # volunteer panel shows "No shifts" even though shows exist.
            for role in ('Door', 'Bar', 'Bar', 'House Manager'):
                shift_id = f"vs_{uuid.uuid4().hex[:8]}"
                db.execute(
                    f"INSERT INTO {p}_volunteer_shifts (id, show_id, role) VALUES (?, ?, ?)",
                    (shift_id, show_id, role)
                )
            new_shows += 1
            print(f"  [new show]  {title}  {iso_date}")

    db.commit()
    db.close()
    print(f"[shows] Done — {new_types} new types, {new_shows} new shows, {skipped} skipped")
    return {"ok": True, "new_types": new_types, "new_shows": new_shows, "skipped": skipped}


def scrape_shows_into(tenant):
    """box-office/sync: scrape new shows, return {ok, scraped, new_instances}."""
    result = scrape_shows(tenant=tenant)
    return {
        "ok":            result.get("ok", False),
        "scraped":       result.get("new_types", 0) + result.get("skipped", 0),
        "new_instances": result.get("new_shows", 0),
        "error":         result.get("error"),
    }


def sync_booking_status(tenant=None):
    """
    Re-scrape the shows page and check each show card for sold-out indicators.
    Updates tickets_sold in the DB (sentinel value 255 = sold-out, capacity unknown).
    Returns {ok, scraped, synced, sold_out}.
    """
    import requests
    from bs4 import BeautifulSoup

    p = _prefix(tenant)
    print(f"[booking-sync] Fetching {SHOWS_URL} …")
    try:
        resp = requests.get(SHOWS_URL, timeout=15, headers=HEADERS)
        resp.raise_for_status()
    except Exception as exc:
        return {"ok": False, "error": str(exc), "scraped": 0, "synced": 0, "sold_out": 0}

    soup = BeautifulSoup(resp.text, "html.parser")
    scraped = synced = sold_out_count = 0
    db = _db(tenant)

    for item in soup.select("div.summary-item, article.eventlist-event"):
        title_el = (
            item.select_one(".summary-title a") or item.select_one(".summary-title")
            or item.select_one(".eventlist-title a") or item.select_one(".eventlist-title")
            or item.find(["h1", "h2", "h3"])
        )
        if not title_el:
            continue
        title = title_el.get_text(strip=True)
        if len(title) < 3:
            continue

        scraped += 1
        item_text = item.get_text(" ", strip=True).lower()
        is_sold_out = "sold out" in item_text or "soldout" in item_text or "exhaurit" in item_text

        # Match by title (case-insensitive, partial OK)
        rows = db.execute(
            f"SELECT id, capacity, tickets_sold FROM {p}_shows WHERE LOWER(title) = LOWER(?)",
            (title,)
        ).fetchall()

        if not rows:
            # Try partial match
            rows = db.execute(
                f"SELECT id, capacity, tickets_sold FROM {p}_shows WHERE LOWER(title) LIKE ?",
                (f"%{title[:20].lower()}%",)
            ).fetchall()

        for row in rows:
            synced += 1
            if is_sold_out:
                sold_out_count += 1
                cap = row["capacity"] or 0
                sentinel = max(cap, 255) if cap > 0 else 255
                db.execute(
                    f"UPDATE {p}_shows SET tickets_sold = ? WHERE id = ?",
                    (sentinel, row["id"])
                )
            else:
                # Not sold out — clear any prior sold-out sentinel if capacity unknown
                if row["capacity"] == 0 and row["tickets_sold"] == 255:
                    db.execute(
                        f"UPDATE {p}_shows SET tickets_sold = 0 WHERE id = ?",
                        (row["id"],)
                    )

    db.commit()
    db.close()
    print(f"[booking-sync] Done — {scraped} scraped, {synced} matched, {sold_out_count} sold out")
    return {"ok": True, "scraped": scraped, "synced": synced, "sold_out": sold_out_count}


# ── Classes scraper ───────────────────────────────────────────────────────────

def _parse_fields(text: str) -> dict:
    fields: dict[str, str] = {}
    parts = [p.strip() for p in text.split("|")]
    i = 0
    while i < len(parts):
        part = parts[i]
        m = re.match(r"^([A-Z][A-Z\s/]+):\s*(.*)$", part)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            val = m.group(2).strip()
            if not val and i + 1 < len(parts):
                i += 1
                val = parts[i].strip()
            fields[key] = val
        i += 1
    return fields


def _parse_fee(text: str):
    m = re.search(r"[€$£]\s*[\d,]+(?:\.\d{1,2})?(?:\s*/\s*\w+)?", text)
    return m.group(0).strip() if m else None


def _resolve_schedule(fields: dict, text: str) -> str:
    times_raw = fields.get("times") or fields.get("time") or ""
    day_raw   = (fields.get("day") or fields.get("starts") or fields.get("dates") or "").strip()

    day = ""
    for d in ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]:
        if d.lower() in day_raw.lower():
            day = d
            break

    if not day and times_raw:
        for d in ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]:
            if d.lower() in times_raw.lower():
                day = d
                break

    time_str = ""
    m = re.search(r"(\d{1,2})[:.h](\d{2})\s*(am|pm)?", times_raw, re.IGNORECASE)
    if m:
        h, mn = int(m.group(1)), int(m.group(2))
        ampm = (m.group(3) or "").lower()
        if ampm == "pm" and h != 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        time_str = f"{h:02d}:{mn:02d}"

    if day and time_str:
        return f"{day} {time_str}"
    if day:
        return day

    # Fallback: regex on full text
    for d in ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]:
        m = re.search(rf"\b{d}\b[^,\n]*([\d]{{1,2}}[:.h][\d]{{2}})?", text, re.IGNORECASE)
        if m:
            time_m = re.search(r"\d{1,2}[:.h]\d{2}", m.group(0))
            t = time_m.group(0).replace("h", ":").replace(".", ":") if time_m else ""
            return f"{d} {t}".strip() if t else d
    return ""


def _extract_classes(soup) -> list[dict]:
    wrappers = soup.find_all("div", class_="list-item-content__text-wrapper")
    results = []
    title_counts: dict[str, int] = {}

    for el in wrappers:
        h2 = el.find("h2")
        if not h2:
            continue
        raw_title = h2.get_text(strip=True)
        if not raw_title or len(raw_title) < 4:
            continue

        text   = el.get_text(" | ", strip=True)
        fields = _parse_fields(text)
        schedule = _resolve_schedule(fields, text)
        fee      = fields.get("price") or fields.get("fee") or _parse_fee(text)
        teacher  = fields.get("teacher") or fields.get("teachers") or ""

        title_counts[raw_title] = title_counts.get(raw_title, 0) + 1
        count = title_counts[raw_title]
        title = f"{raw_title} ({teacher})" if (count > 1 and teacher) else raw_title

        results.append({"title": title, "schedule": schedule, "fee": fee, "teacher": teacher})

    # Fix first-occurrence of duplicated titles
    seen_raw: dict[str, list] = {}
    for r in results:
        base = r["title"].split(" (")[0]
        seen_raw.setdefault(base, []).append(r)
    for base, group in seen_raw.items():
        if len(group) > 1:
            for r in group:
                if r["title"] == base and r.get("teacher"):
                    r["title"] = f"{base} ({r['teacher']})"

    return results


def scrape_classes(tenant=None):
    import requests
    from bs4 import BeautifulSoup

    p = _prefix(tenant)
    print(f"[classes] Fetching {CLASSES_URL} …")
    try:
        resp = requests.get(CLASSES_URL, timeout=15, headers=HEADERS)
        resp.raise_for_status()
    except Exception as exc:
        print(f"[classes] ERROR: {exc}")
        return {"ok": False, "error": str(exc), "new_classes": 0, "updated_classes": 0}

    soup = BeautifulSoup(resp.text, "html.parser")
    classes = _extract_classes(soup)
    print(f"[classes] Extracted {len(classes)} classes from page")

    db = _db(tenant)
    _ensure_soft_delete_cols(db, f'{p}_classes')
    new_count = updated_count = skipped = 0

    for cls_data in classes:
        title    = (cls_data.get("title") or "").strip()
        schedule = (cls_data.get("schedule") or "").strip()
        fee      = cls_data.get("fee")
        teacher  = (cls_data.get("teacher") or "").strip() or None

        if not title or len(title) < 4:
            continue

        parts         = schedule.split() if schedule else []
        schedule_day  = parts[0] if parts else None
        schedule_time = parts[1] if len(parts) > 1 else None

        existing = db.execute(
            f"SELECT id FROM {p}_classes WHERE name = ?", (title,)
        ).fetchone()

        if existing:
            # Force the class to clear its soft-delete status and mark it active again
            db.execute(
                f"UPDATE {p}_classes SET fee = COALESCE(?, fee), is_active = 1, deleted_at = NULL, restorable_until = NULL WHERE id = ?",
                (fee, existing["id"])
            )
            updated_count += 1
        else:
            class_id = f"cls_{uuid.uuid4().hex[:8]}"
            db.execute(
                f"INSERT INTO {p}_classes (id, name, instructor, schedule_day, schedule_time, fee, is_active, created_at) "
                "VALUES (?,?,?,?,?,?,1,?)",
                (class_id, title, teacher, schedule_day, schedule_time, fee,
                 datetime.utcnow().isoformat())
            )
            new_count += 1
            print(f"  [new class]  {title}  ({schedule})")

    db.commit()
    db.close()
    print(f"[classes] Done — {new_count} new, {updated_count} updated, {skipped} skipped")
    return {"ok": True, "new_classes": new_count, "updated_classes": updated_count}


def scrape_classes_into(tenant):
    return scrape_classes(tenant=tenant)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Scrape BigYes website into vessel DB")
    parser.add_argument("--shows",   action="store_true")
    parser.add_argument("--classes", action="store_true")
    parser.add_argument("--both",    action="store_true", default=True)
    args = parser.parse_args()

    run_shows   = args.shows   or args.both
    run_classes = args.classes or args.both

    if run_shows:
        scrape_shows(tenant=None)
    if run_classes:
        scrape_classes(tenant=None)


if __name__ == "__main__":
    main()
