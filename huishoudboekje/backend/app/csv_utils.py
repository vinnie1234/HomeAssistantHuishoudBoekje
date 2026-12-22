"""CSV export and flexible Dutch-bank-friendly CSV import."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import Any


def parse_nl_amount(raw: str) -> float:
    """Parse amounts like '1.234,56', '-42,50', '42.50', '€ 12,00'."""
    cleaned = raw.strip().replace("€", "").replace("EUR", "").replace(" ", "")
    if not cleaned:
        raise ValueError("Leeg bedrag")
    # If both '.' and ',' appear, determine decimal separator by last occurrence
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    return float(cleaned)


def parse_flexible_date(raw: str) -> str:
    """Parse YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY, or YYYYMMDD (ING/Rabo export)."""
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y%m%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Onbekend datumformaat: {raw}")


def parse_csv_preview(content: str) -> dict[str, Any]:
    """Detect delimiter & headers and return sample rows for mapping."""
    sample = content[:4096]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    headers = list(reader.fieldnames or [])
    rows = []
    for i, row in enumerate(reader):
        if i >= 200:
            break
        rows.append(row)

    # Smart auto-detection for ING, Rabobank, ABN AMRO, or generic CSVs
    lower_map = {h.lower(): h for h in headers}

    def _find(*candidates: str) -> str | None:
        for cand in candidates:
            for low, orig in lower_map.items():
                if cand in low:
                    return orig
        return None

    return {
        "delimiter": delimiter,
        "headers": headers,
        "row_count": len(rows),
        "sample_rows": rows[:8],
        "suggested_mapping": {
            "date": _find("datum", "date", "boekdatum", "transactiedatum"),
            "name": _find("naam", "omschrijving", "tegenrekening", "description", "merchant"),
            "amount": _find("bedrag", "amount"),
            "direction": _find("af bij", "credit/debit", "type", "richting"),
            "notes": _find("mededelingen", "opmerking", "notes", "omschrijving-1"),
        },
    }


def extract_csv_transactions(
    content: str,
    *,
    date_col: str,
    name_col: str,
    amount_col: str,
    direction_col: str | None = None,
    notes_col: str | None = None,
    account_id: str,
    default_category_id: str | None = None,
) -> list[dict[str, Any]]:
    sample = content[:4096]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    parsed: list[dict[str, Any]] = []

    for row in reader:
        raw_date = (row.get(date_col) or "").strip()
        raw_name = (row.get(name_col) or "").strip()
        raw_amount = (row.get(amount_col) or "").strip()
        if not raw_date or not raw_amount:
            continue
        try:
            iso_date = parse_flexible_date(raw_date)
            amt = parse_nl_amount(raw_amount)
        except ValueError:
            continue

        kind = "expense"
        if direction_col and row.get(direction_col):
            dir_val = row[direction_col].strip().lower()
            if dir_val in ("bij", "credit", "cr", "c", "+", "income", "inkomst"):
                kind = "income"
            elif dir_val in ("af", "debet", "debit", "db", "d", "-", "expense", "uitgave"):
                kind = "expense"
        elif amt > 0 and not re.match(r"^\s*-", raw_amount):
            # Signed positive vs negative convention when no Af/Bij column exists
            kind = "income"
        elif amt < 0:
            kind = "expense"

        parsed.append(
            {
                "date": iso_date,
                "name": raw_name or "Geïmporteerde boeking",
                "kind": kind,
                "amount": round(abs(amt), 2),
                "account_id": account_id,
                "category_id": default_category_id,
                "notes": (row.get(notes_col) or "").strip() or None if notes_col else None,
            }
        )
    return parsed


def export_transactions_csv(entries: list[dict[str, Any]]) -> str:
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        ["Datum", "Naam", "Type", "Bedrag", "Rekening", "Categorie", "Persoon", "Bron", "Status", "Notities"]
    )
    for e in entries:
        amt = float(e["amount"])
        signed = f"{amt:.2f}" if e["kind"] == "income" else f"-{amt:.2f}"
        writer.writerow(
            [
                e["date"],
                e["name"],
                e["kind"],
                signed.replace(".", ","),
                e.get("account_name") or "",
                e.get("category_name") or "",
                e.get("person_name") or "",
                e.get("source") or "",
                e.get("status") or "",
                e.get("notes") or "",
            ]
        )
    return output.getvalue()
