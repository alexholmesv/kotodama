"""Unified ingestion utility for vessel bulk-upload file streams.

Supports both ``.csv`` (via :class:`csv.DictReader`) and ``.xlsx`` (via
``openpyxl``).  Both branches yield the same normalised row structure so the
calling route can process every file type through a single, identical pipeline.

Canonical output key order: ``name``, ``email``, ``role_type``, ``identity``,
``password`` — matching the bulk-upload database write contract.
"""
import csv
import io
from typing import Generator

# ---------------------------------------------------------------------------
# Column aliases — maps canonical key → accepted header variants (case-fold)
# ---------------------------------------------------------------------------
_ALIASES: dict[str, list[str]] = {
    "name":      ["name", "full_name", "full name"],
    "email":     ["email", "e-mail", "e_mail"],
    "role_type": ["role_type", "role type", "role"],
    "identity":  ["identity", "type", "user_type", "user type"],
    "password":  ["password", "passwords", "pass"],
    "meetup_alias": ["meetup_alias", "meetup alias", "meetup_name", "meetup name", "meetup"],
}

# Applied when the sheet omits the respective column entirely or leaves it blank.
_DEFAULTS: dict[str, str] = {
    "role_type": "Patron",
    "identity":  "student",
}


def _resolve_header(raw_header: str) -> str | None:
    """Map a raw spreadsheet header to its canonical key, or *None* if unknown.

    Args:
        raw_header: Header string as it appears in the file (arbitrary case /
                    whitespace).

    Returns:
        Canonical key string, or ``None`` when the header has no known alias.
    """
    normalised = raw_header.strip().lower()
    for canonical, aliases in _ALIASES.items():
        if normalised in aliases:
            return canonical
    return None


def _normalise_row(raw: dict[str, str]) -> dict[str, str]:
    """Translate raw header-keyed row into the canonical six-key structure.

    Args:
        raw: Dict mapping original header strings to cell values.

    Returns:
        Dict with exactly the six canonical keys.  Missing or blank values
        receive their configured default; ``password`` has no default and is
        returned as an empty string when absent (the route's
        ``_bulk_resolve_password`` handles the env-var fallback).
    """
    mapped: dict[str, str] = {}
    for raw_key, value in raw.items():
        canonical = _resolve_header(raw_key)
        if canonical and canonical not in mapped:
            mapped[canonical] = (value or "").strip()

    # Ensure all six canonical keys are present.
    for key in ("name", "email", "role_type", "identity", "password", "meetup_alias"):
        if key not in mapped or not mapped[key]:
            mapped[key] = _DEFAULTS.get(key, "")

    # Known synonyms only — unknown values are left for the route to reject.
    ident = mapped["identity"].strip().lower().replace(" ", "_").replace("-", "_")
    mapped["identity"] = {"performer": "student", "sm": "stage_manager"}.get(ident, ident)

    return mapped


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_bulk_upload_file(
    file_storage,
) -> Generator[dict[str, str], None, None]:
    """Parse a werkzeug ``FileStorage`` object into normalised person dicts.

    Dispatches to the CSV or XLSX branch based on the uploaded filename
    extension.  Each yielded dict has exactly the keys:
    ``name``, ``email``, ``role_type``, ``identity``, ``password``, ``meetup_alias``
    (the last is optional in the sheet and an empty string when absent).

    Args:
        file_storage: A :class:`werkzeug.datastructures.FileStorage` instance
                      whose ``filename`` ends with ``.csv`` or ``.xlsx``.

    Yields:
        Normalised, default-filled row dicts ready for the database write
        pipeline.

    Raises:
        ValueError: When the file extension is not ``.csv`` or ``.xlsx``.
    """
    filename = (file_storage.filename or "").lower()

    if filename.endswith(".csv"):
        yield from _parse_csv(file_storage)
    elif filename.endswith(".xlsx"):
        yield from _parse_xlsx(file_storage)
    else:
        raise ValueError(
            f"Unsupported file format '{filename}'. "
            "Only .csv and .xlsx uploads are accepted."
        )


def _parse_csv(
    file_storage,
) -> Generator[dict[str, str], None, None]:
    """CSV branch — decode bytes with UTF-8-SIG then route through DictReader.

    Args:
        file_storage: Werkzeug file handle positioned at the start of a CSV
                      stream.

    Yields:
        Normalised row dicts.
    """
    content = file_storage.read().decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(content))
    for row in reader:
        yield _normalise_row(dict(row))


def _parse_xlsx(
    file_storage,
) -> Generator[dict[str, str], None, None]:
    """XLSX branch — load workbook with openpyxl and iterate the active sheet.

    The first row of the active worksheet is treated as the header row.
    Completely blank rows (all cells evaluate to falsy after stripping) are
    silently skipped to avoid injecting empty records.

    Args:
        file_storage: Werkzeug file handle positioned at the start of an XLSX
                      byte stream.

    Yields:
        Normalised row dicts.
    """
    import openpyxl  # lazy import — only required when an .xlsx is uploaded

    wb = openpyxl.load_workbook(
        io.BytesIO(file_storage.read()),
        read_only=True,
        data_only=True,
    )
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)

    # Extract header row and map positions to canonical keys.
    try:
        raw_headers = next(rows_iter)
    except StopIteration:
        return  # Empty sheet — nothing to yield.

    # Build positional index: col_index → canonical_key (or None to skip)
    col_map: list[str | None] = [
        _resolve_header(str(h)) if h is not None else None
        for h in raw_headers
    ]

    for raw_row in rows_iter:
        raw: dict[str, str] = {}
        for idx, cell_value in enumerate(raw_row):
            if idx < len(col_map) and col_map[idx]:
                raw[col_map[idx]] = str(cell_value).strip() if cell_value is not None else ""

        # Skip completely blank rows.
        if not any(raw.values()):
            continue

        yield _normalise_row(raw)

    wb.close()
