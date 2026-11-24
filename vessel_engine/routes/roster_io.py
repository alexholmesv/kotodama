"""vessel_engine/routes/roster_io.py — Performer roster export + import template.

Routes:
  GET /api/person/export           — download the roster (?format=xlsx|csv, default xlsx)
  GET /api/person/import-template  — blank sheet with the columns the importer accepts

The import itself lives in roster.py (``/api/person/bulk-upload``); this module
only produces the files people download from the Performers page.

Spreadsheet-injection guard: any text cell beginning with = + - @ (or tab/CR)
is prefixed with an apostrophe so Excel/Sheets never evaluates it as a formula.
"""
import csv
import io
from datetime import date

from flask import Response, g, request

from vessel_engine.auth import require_sm_access
from vessel_engine.db import get_clients_as_users, log_action
from vessel_engine.routes import vessel_bp
from vessel_engine.routes._helpers import _actor

EXPORT_HEADERS = ["Name", "Email", "Identity", "Role Type", "Status", "Volunteer", "Classes"]
TEMPLATE_HEADERS = ["name", "email", "identity", "role_type", "password", "meetup_alias"]
TEMPLATE_EXAMPLE = ["Taro Yamada", "taro@example.com", "student", "Patron", "", "taro_y"]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value) -> str:
    """Neutralise formula-leading text so spreadsheets treat it as plain text."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_LEAD) else text


def _roster_rows() -> list[list[str]]:
    """Build export rows (list of cell lists) for every non-deleted member."""
    rows = []
    for u in get_clients_as_users(g.tenant, include_inactive=True):
        classes = "; ".join(c.get("title", "") for c in (u.get("enrolled_classes") or []))
        rows.append([
            _safe_cell(u.get("name")),
            _safe_cell(u.get("email")),
            _safe_cell(u.get("identity") or "student"),
            _safe_cell(u.get("role_type") or "Patron"),
            "Active" if u.get("is_active") else "Inactive",
            "Yes" if u.get("is_volunteer") else "No",
            _safe_cell(classes),
        ])
    return rows


def _csv_response(headers: list[str], rows: list[list[str]], filename: str) -> Response:
    """Return a UTF-8-with-BOM CSV (BOM keeps Japanese names intact in Excel)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    body = "﻿" + buf.getvalue()
    return Response(body, mimetype="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{filename}.csv"',
        "Cache-Control": "no-store",
    })


def _xlsx_response(headers: list[str], rows: list[list[str]], filename: str,
                   sheet_title: str) -> Response:
    """Return an .xlsx workbook with a bold header row and sensible widths."""
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)
    for idx, head in enumerate(headers, start=1):
        longest = max([len(str(head))] + [len(str(r[idx - 1])) for r in rows if idx - 1 < len(r)])
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = min(longest + 2, 48)
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return Response(out.getvalue(), mimetype=XLSX_MIME, headers={
        "Content-Disposition": f'attachment; filename="{filename}.xlsx"',
        "Cache-Control": "no-store",
    })


def _respond(headers, rows, filename, sheet_title):
    """Pick CSV or XLSX from ?format= (anything but 'csv' means xlsx)."""
    if (request.args.get("format") or "xlsx").lower() == "csv":
        return _csv_response(headers, rows, filename)
    return _xlsx_response(headers, rows, filename, sheet_title)


@vessel_bp.route("/api/person/export", methods=["GET"])
@require_sm_access
def api_person_export():
    """Download the full performer roster as XLSX (default) or CSV."""
    slug = (g.tenant.get("vessel_slug") or g.tenant.get("slug") or "vessel")
    rows = _roster_rows()
    ae, an, ar = _actor()
    log_action(g.tenant, ae, an, ar, "roster_exported",
               f"Exported {len(rows)} members", request.remote_addr)
    return _respond(EXPORT_HEADERS, rows, f"{slug}-performers-{date.today().isoformat()}",
                    "Performers")


@vessel_bp.route("/api/person/import-template", methods=["GET"])
@require_sm_access
def api_person_import_template():
    """Download a blank import sheet (headers + one example row)."""
    return _respond(TEMPLATE_HEADERS, [TEMPLATE_EXAMPLE], "performer-import-template",
                    "Performers")
