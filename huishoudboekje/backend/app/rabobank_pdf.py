"""Rabobank PDF bank statement & transaction overview parser.

Supports both official Rabobank Rekeningafschrift PDFs (with Debet/Credit or Af/Bij
and Saldo columns) and Rabo Online Bankieren / Rabo App Transactieoverzicht PDFs.
Uses pdfplumber coordinate-aware word extraction so multi-line descriptions and
side-by-side amount/balance columns stay cleanly separated.
"""

from __future__ import annotations

import contextlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import pdfplumber

from .csv_utils import parse_nl_amount

DUTCH_MONTHS = {
    "jan": 1,
    "januari": 1,
    "feb": 2,
    "februari": 2,
    "mrt": 3,
    "maa": 3,
    "maart": 3,
    "apr": 4,
    "april": 4,
    "mei": 5,
    "jun": 6,
    "juni": 6,
    "jul": 7,
    "juli": 7,
    "aug": 8,
    "augustus": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "okt": 10,
    "oktober": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

RABO_CODES = {
    "bc",
    "ba",
    "bg",
    "cb",
    "ck",
    "db",
    "ei",
    "fb",
    "ga",
    "gb",
    "ic",
    "id",
    "ma",
    "ov",
    "sb",
    "sp",
    "st",
    "tb",
    "wb",
}

IBAN_RE = re.compile(
    r"\b(NL\d{2}\s?[A-Z]{4}\s?\d{4}\s?\d{4}\s?\d{2}(?![0-9])|"
    r"[A-Z]{2}\d{2}\s?[A-Z0-9]{4}(?:\s?\d{4}){2,4}(?:\s?\d{1,4})?(?![0-9]))"
)
DATE_FULL_RE = re.compile(r"^(\d{2}[-/]\d{2}[-/]\d{2,4}|\d{4}[-/]\d{2}[-/]\d{2})\b")
DATE_SHORT_RE = re.compile(r"^(\d{1,2}-\d{1,2})(?!\d|[-/]\d)")
DATE_TEXT_RE = re.compile(
    r"^(\d{1,2})\s+(jan(?:uari)?|feb(?:ruari)?|mrt|maa(?:rt)?|apr(?:il)?|mei|jun(?:i)?|jul(?:i)?|"
    r"aug(?:ustus)?|sep(?:t|tember)?|okt(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?:\s+(\d{4}))?\b",
    re.IGNORECASE,
)

# Matches numbers like 1.234,56 | -42,10 | + 300,00 | € -42,10 | 42,10- | 42,10 (bij) | 1.437,85 CR
AMOUNT_TOKEN_RE = re.compile(
    r"^(?:(?P<pre_sign>[+-])\s*)?"
    r"(?:€|EUR)?\s*"
    r"(?P<mid_sign>[+-])?\s*"
    r"(?P<num>(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})"
    r"(?:\s*(?P<post_sign>[+-]|CR|DB|D|C|af|bij|\(af\)|\(bij\)))?$",
    re.IGNORECASE,
)

FOOTER_STOP_PATTERNS = (
    re.compile(r"^(?:blad|pagina)\s+\d+\s+van\s+\d+", re.IGNORECASE),
    re.compile(r"^verklaring\s+van\s+gebruikte\s+codes", re.IGNORECASE),
    re.compile(r"^(?:eindsaldo|nieuw\s+saldo|totaal\s+(?:bijgeschreven|afgeschreven))", re.IGNORECASE),
    re.compile(r"^(?:rabobank\s+nederland|co[öo]peratieve\s+rabobank)", re.IGNORECASE),
    re.compile(r"^(?:bic\s*:|kvk\s|deze\s+informatie|let\s+op\s*:)", re.IGNORECASE),
    re.compile(r"^(?:overdracht|transport)\b", re.IGNORECASE),
)

METADATA_DATE_RE = re.compile(r"\b(\d{2})[-/](\d{2})[-/](\d{4})\b")
PERIOD_RE = re.compile(
    r"(?:periode|van)\s*:?\s*(\d{2}[-/]\d{2}[-/]\d{4})\s*(?:t/m|tot(?:\s+en\s+met)?|-)\s*(\d{2}[-/]\d{2}[-/]\d{4})",
    re.IGNORECASE,
)
CREATED_DATE_RE = re.compile(
    r"(?:datum\s+aanmaak|aanmaakdatum|printdatum|afschriftdatum|datum)\s*:?\s*(\d{2}[-/]\d{2}[-/]\d{4})",
    re.IGNORECASE,
)
OPENING_BAL_RE = re.compile(
    r"(?:beginsaldo|vorig\s+saldo)[^0-9€+-]*([+-]?\s*(?:€|EUR)?\s*[+-]?\s*(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?:\s*(?:CR|DB|D|-|\+))?)",
    re.IGNORECASE,
)
CLOSING_BAL_RE = re.compile(
    r"(?:eindsaldo|nieuw\s+saldo)[^0-9€+-]*([+-]?\s*(?:€|EUR)?\s*[+-]?\s*(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?:\s*(?:CR|DB|D|-|\+))?)",
    re.IGNORECASE,
)
HOLDER_RE = re.compile(r"ten\s+name\s+van\s*:?\s*(.+)", re.IGNORECASE)


@dataclass
class PdfWord:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class PdfLine:
    top: float
    words: list[PdfWord]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass
class ColumnLayout:
    header_top: float
    header_bottom: float
    debet_span: tuple[float, float] | None = None
    credit_span: tuple[float, float] | None = None
    amount_span: tuple[float, float] | None = None
    balance_span: tuple[float, float] | None = None
    code_x: tuple[float, float] | None = None
    desc_x: tuple[float, float] | None = None


@dataclass
class ParsedPdfResult:
    metadata: dict[str, Any]
    transactions: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


def _normalize_iban(raw: str) -> str:
    return re.sub(r"\s+", "", raw).upper()


def _parse_signed_amount_str(raw: str) -> tuple[float, str | None] | None:
    """Parse an amount string and return (abs_amount, 'income'|'expense'|None)."""
    s = raw.strip()
    m = AMOUNT_TOKEN_RE.match(s)
    if not m:
        return None
    num_str = m.group("num")
    try:
        val = abs(parse_nl_amount(num_str))
    except ValueError:
        return None

    signs = [
        (m.group("pre_sign") or "").strip(),
        (m.group("mid_sign") or "").strip(),
        (m.group("post_sign") or "").strip().lower(),
    ]
    kind: str | None = None
    for tok in signs:
        if not tok:
            continue
        if tok in ("-", "db", "d", "af", "(af)"):
            kind = "expense"
            break
        if tok in ("+", "cr", "c", "bij", "(bij)"):
            kind = "income"
            break
    return round(val, 2), kind


def _parse_balance_str(raw: str) -> float | None:
    parsed = _parse_signed_amount_str(raw)
    if not parsed:
        return None
    val, kind = parsed
    return -val if kind == "expense" else val


def _group_words_into_lines(words: list[dict[str, Any]], tolerance: float = 3.2) -> list[PdfLine]:
    if not words:
        return []
    sorted_words = sorted(
        (
            PdfWord(
                text=str(w["text"]).strip(),
                x0=float(w["x0"]),
                x1=float(w["x1"]),
                top=float(w["top"]),
                bottom=float(w["bottom"]),
            )
            for w in words
            if str(w.get("text", "")).strip()
        ),
        key=lambda w: (w.top, w.x0),
    )
    lines: list[PdfLine] = []
    for w in sorted_words:
        if lines and abs(w.top - lines[-1].top) <= tolerance:
            lines[-1].words.append(w)
        else:
            lines.append(PdfLine(top=w.top, words=[w]))
    for line in lines:
        line.words.sort(key=lambda w: w.x0)
    return lines


def _detect_column_layout(lines: list[PdfLine]) -> ColumnLayout | None:
    """Detect column header positions on a page (supports single-line and 2-line wrapped Rabobank headers)."""
    for idx, line in enumerate(lines):
        low = line.text.lower()
        next_low = (
            lines[idx + 1].text.lower() if idx + 1 < len(lines) and (lines[idx + 1].top - line.top) <= 18.0 else ""
        )
        combined_low = f"{low} {next_low}"

        has_date_col = "datum" in combined_low or "rente" in low
        has_desc_col = any(k in combined_low for k in ("omschrijving", "naam", "tegenrekening"))
        has_money_col = any(k in low for k in ("bedrag", "debet", "credit", "af", "bij", "saldo"))
        if not (has_money_col and (has_date_col or has_desc_col)):
            continue

        header_bottom = line.top
        if next_low.strip() in ("datum", "rente datum", "opnamedatum"):
            header_bottom = lines[idx + 1].top

        layout = ColumnLayout(header_top=line.top, header_bottom=header_bottom)

        # Group multi-word column headers like "Bedrag af (debet)" and "Bedrag bij (credit)"
        words = line.words
        i = 0
        while i < len(words):
            w = words[i]
            t = w.text.lower().strip(":.")

            # Multi-word "Bedrag af (debet)" / "Bedrag bij (credit)" / "Bedrag af" / "Bedrag bij"
            if t == "bedrag" and i + 1 < len(words):
                nxt = words[i + 1].text.lower().strip(":.()")
                if nxt in ("af", "debet", "bij", "credit"):
                    end_x1 = words[i + 1].x1
                    consumed = 2
                    if i + 2 < len(words):
                        trd = words[i + 2].text.lower().strip(":.()")
                        if trd in ("debet", "credit", "af", "bij") and (words[i + 2].x0 - words[i + 1].x1) < 25:
                            end_x1 = words[i + 2].x1
                            consumed = 3
                    span = (w.x0, end_x1)
                    if nxt in ("af", "debet"):
                        layout.debet_span = span
                    else:
                        layout.credit_span = span
                    i += consumed
                    continue

            if t in ("af", "debet", "(debet)", "afschrijving"):
                end_x1 = w.x1
                if i + 1 < len(words) and words[i + 1].text.lower().strip("()") in ("debet", "af"):
                    end_x1 = words[i + 1].x1
                    i += 1
                layout.debet_span = (w.x0, end_x1)
            elif t in ("bij", "credit", "(credit)", "bijschrijving"):
                end_x1 = w.x1
                if i + 1 < len(words) and words[i + 1].text.lower().strip("()") in ("credit", "bij"):
                    end_x1 = words[i + 1].x1
                    i += 1
                layout.credit_span = (w.x0, end_x1)
            elif t.startswith("bedrag"):
                layout.amount_span = (w.x0, w.x1)
            elif t.startswith("saldo"):
                layout.balance_span = (w.x0, w.x1)
            elif t in ("code", "type", "mutatiesoort"):
                layout.code_x = (w.x0 - 10.0, w.x1 + 20.0)
            elif "omschrijving" in t or "naam" in t:
                layout.desc_x = (w.x0 - 10.0, w.x1 + 120.0)
            i += 1

        if (
            layout.debet_span is not None
            or layout.credit_span is not None
            or layout.amount_span is not None
            or layout.balance_span is not None
        ):
            return layout
    return None


def _classify_column(word: PdfWord, layout: ColumnLayout) -> str | None:
    """Assign an amount word to the matching or nearest detected money column."""
    cols: list[tuple[str, tuple[float, float]]] = []
    if layout.debet_span is not None:
        cols.append(("debet", layout.debet_span))
    if layout.credit_span is not None:
        cols.append(("credit", layout.credit_span))
    if layout.amount_span is not None:
        cols.append(("amount", layout.amount_span))
    if layout.balance_span is not None:
        cols.append(("balance", layout.balance_span))
    if not cols:
        return None

    w_cx = (word.x0 + word.x1) / 2.0

    # 1. Exact/near containment within header phrase span [x0 - 20, x1 + 15]
    contained = [
        (name, span)
        for name, span in cols
        if (span[0] - 20.0) <= w_cx <= (span[1] + 15.0) or (span[0] - 15.0) <= word.x1 <= (span[1] + 15.0)
    ]
    if len(contained) == 1:
        return contained[0][0]

    # 2. Nearest column by minimum distance to center / right edge (numbers are right-aligned under headers)
    def _dist(span: tuple[float, float]) -> float:
        col_cx = (span[0] + span[1]) / 2.0
        return min(abs(w_cx - col_cx), abs(word.x1 - span[1]))

    best_col, best_span = min(cols, key=lambda item: _dist(item[1]))
    if _dist(best_span) <= 75.0:
        return best_col
    return None


def _extract_metadata(all_text: str) -> dict[str, Any]:
    iban: str | None = None
    for m in IBAN_RE.finditer(all_text):
        cand = _normalize_iban(m.group(1))
        if "RABO" in cand:
            iban = cand
            break
    if not iban:
        m = IBAN_RE.search(all_text)
        if m:
            iban = _normalize_iban(m.group(1))

    period_start: str | None = None
    period_end: str | None = None
    pm = PERIOD_RE.search(all_text)
    if pm:
        try:
            period_start = datetime.strptime(pm.group(1).replace("/", "-"), "%d-%m-%Y").date().isoformat()
            period_end = datetime.strptime(pm.group(2).replace("/", "-"), "%d-%m-%Y").date().isoformat()
        except ValueError:
            pass

    created_date: str | None = None
    cm = CREATED_DATE_RE.search(all_text)
    if cm:
        with contextlib.suppress(ValueError):
            created_date = datetime.strptime(cm.group(1).replace("/", "-"), "%d-%m-%Y").date().isoformat()

    # Fallback statement year from any DD-MM-YYYY date in header text
    statement_year: int | None = None
    if period_end:
        statement_year = int(period_end[:4])
    elif created_date:
        statement_year = int(created_date[:4])
    else:
        for dm in METADATA_DATE_RE.finditer(all_text):
            yr = int(dm.group(3))
            if 2000 <= yr <= 2100:
                statement_year = yr
                break

    opening_balance: float | None = None
    om = OPENING_BAL_RE.search(all_text)
    if om:
        opening_balance = _parse_balance_str(om.group(1))

    closing_balance: float | None = None
    clm = CLOSING_BAL_RE.search(all_text)
    if clm:
        closing_balance = _parse_balance_str(clm.group(1))

    holder: str | None = None
    hm = HOLDER_RE.search(all_text)
    if hm:
        holder = hm.group(1).strip().splitlines()[0].strip()

    return {
        "iban": iban,
        "iban_last4": iban[-4:] if iban else None,
        "account_holder": holder,
        "period_start": period_start,
        "period_end": period_end,
        "created_date": created_date,
        "statement_year": statement_year,
        "opening_balance": opening_balance,
        "closing_balance": closing_balance,
    }


def _resolve_date(
    raw_token: str,
    block_text: str,
    metadata: dict[str, Any],
) -> tuple[str, bool]:
    """Return (iso_date, year_was_guessed)."""
    s = raw_token.strip().replace("/", "-")

    # 1. Explicit YYYY-MM-DD or DD-MM-YYYY or DD-MM-YY
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d-%m-%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat(), False
        except ValueError:
            continue

    # 2. Dutch text date e.g. '12 dec 2026' or '12 dec'
    tm = DATE_TEXT_RE.match(raw_token.strip())
    if tm:
        day = int(tm.group(1))
        month = DUTCH_MONTHS[tm.group(2).lower()]
        year_str = tm.group(3)
        if year_str:
            return date(int(year_str), month, day).isoformat(), False
        inferred_year, guessed = _infer_year_for_month(month, block_text, metadata)
        return date(inferred_year, month, day).isoformat(), guessed

    # 3. Short DD-MM
    sm = DATE_SHORT_RE.match(s)
    if sm:
        d_s, m_s = sm.group(1).split("-")
        day, month = int(d_s), int(m_s)
        inferred_year, guessed = _infer_year_for_month(month, block_text, metadata)
        return date(inferred_year, month, day).isoformat(), guessed

    raise ValueError(f"Onbekende datum: {raw_token}")


def _infer_year_for_month(month: int, block_text: str, metadata: dict[str, Any]) -> tuple[int, bool]:
    # Check Verwerkingsdatum / Boekdatum inside the transaction block first
    vm = re.search(r"(?:verwerkingsdatum|boekdatum|valutadatum)\s*:?\s*(\d{2})[-/](\d{2})[-/](\d{4})", block_text, re.I)
    if vm:
        return int(vm.group(3)), False

    p_start = metadata.get("period_start")
    p_end = metadata.get("period_end")
    if p_start and p_end:
        sy, sm_val = int(p_start[:4]), int(p_start[5:7])
        ey, em_val = int(p_end[:4]), int(p_end[5:7])
        if sy == ey:
            return sy, False
        if month >= sm_val:
            return sy, False
        if month <= em_val:
            return ey, False

    stmt_year = metadata.get("statement_year")
    if stmt_year:
        created = metadata.get("created_date")
        # If statement was generated in Jan (e.g. 02-01-2027) for Dec transactions
        if created and int(created[5:7]) == 1 and month == 12:
            return int(stmt_year) - 1, False
        return int(stmt_year), False

    return date.today().year, True


def _is_footer_or_header_stop(line_text: str) -> bool:
    s = line_text.strip()
    if not s:
        return True
    return any(pat.match(s) for pat in FOOTER_STOP_PATTERNS)


def _match_line_start_date(line: PdfLine) -> tuple[str, list[PdfWord]] | None:
    """If the line starts with a date at the left margin, return (date_token, remaining_words)."""
    if not line.words:
        return None
    first = line.words[0]
    # Only treat as transaction start if date is near the left edge (x0 < 160)
    if first.x0 > 160:
        return None

    m_full = DATE_FULL_RE.match(first.text)
    if m_full:
        return m_full.group(1), line.words[1:]

    m_short = DATE_SHORT_RE.match(first.text)
    if m_short and len(line.words) >= 2:
        return m_short.group(1), line.words[1:]

    # Dutch textual date across 2 or 3 words: e.g. '12' 'dec' ['2026']
    joined_prefix = " ".join(w.text for w in line.words[:3])
    m_txt = DATE_TEXT_RE.match(joined_prefix)
    if m_txt:
        consumed = 3 if m_txt.group(3) else 2
        return m_txt.group(0), line.words[consumed:]

    return None


def _extract_amounts_from_words(
    words: list[PdfWord],
    layout: ColumnLayout | None,
) -> tuple[float | None, str | None, float | None, bool, list[PdfWord]]:
    """Extract (amount, kind, balance_after, amount_ambiguous, non_amount_words)."""
    # Merge adjacent sign/currency tokens like '-', '€', '42,10' or '42,10', 'CR' into logical amount tokens
    merged: list[tuple[PdfWord, str]] = []
    i = 0
    while i < len(words):
        cur = words[i]
        combined = False
        # Case 1: sign + currency + number (e.g. '-', '€', '42,10')
        if (
            cur.text in ("-", "+")
            and i + 2 < len(words)
            and words[i + 1].text in ("€", "EUR")
            and abs(words[i + 1].x0 - cur.x1) < 25
            and abs(words[i + 2].x0 - words[i + 1].x1) < 25
        ):
            cand_3 = f"{cur.text} {words[i + 1].text} {words[i + 2].text}"
            if _parse_signed_amount_str(cand_3):
                merged.append((PdfWord(cand_3, cur.x0, words[i + 2].x1, cur.top, cur.bottom), cand_3))
                i += 3
                combined = True
        # Case 2: sign/currency + number [+ trailing suffix]
        if not combined and cur.text in ("-", "+", "€", "EUR", "-€", "+€") and i + 1 < len(words):
            nxt = words[i + 1]
            if abs(nxt.x0 - cur.x1) < 25:
                cand_text = f"{cur.text} {nxt.text}"
                if (
                    i + 2 < len(words)
                    and words[i + 2].text.lower() in ("cr", "db", "d", "af", "bij", "(af)", "(bij)", "-", "+")
                    and abs(words[i + 2].x0 - nxt.x1) < 20
                ):
                    cand_3 = f"{cand_text} {words[i + 2].text}"
                    if _parse_signed_amount_str(cand_3):
                        merged.append((PdfWord(cand_3, cur.x0, words[i + 2].x1, cur.top, cur.bottom), cand_3))
                        i += 3
                        combined = True
                if not combined and _parse_signed_amount_str(cand_text):
                    merged.append((PdfWord(cand_text, cur.x0, nxt.x1, cur.top, cur.bottom), cand_text))
                    i += 2
                    combined = True
        # Case 3: number + trailing suffix (e.g. '42,10', 'CR' or '42,10', '-')
        if not combined and i + 1 < len(words):
            nxt = words[i + 1]
            if (
                nxt.text.lower() in ("cr", "db", "d", "af", "bij", "(af)", "(bij)", "-", "+")
                and abs(nxt.x0 - cur.x1) < 20
            ):
                cand_2 = f"{cur.text} {nxt.text}"
                if _parse_signed_amount_str(cand_2):
                    merged.append((PdfWord(cand_2, cur.x0, nxt.x1, cur.top, cur.bottom), cand_2))
                    i += 2
                    combined = True
        if not combined:
            merged.append((cur, cur.text))
            i += 1

    amount_hits: list[tuple[PdfWord, float, str | None]] = []
    non_amount: list[PdfWord] = []
    for w, tok in merged:
        parsed = _parse_signed_amount_str(tok)
        in_layout_col = layout is not None and _classify_column(w, layout) is not None
        # Only treat right-aligned, layout-column, or explicit-currency/signed numbers as table amounts
        is_money_token = (
            in_layout_col or w.x0 >= 220 or "€" in tok or tok.startswith(("+", "-")) or tok.endswith(("-", "+"))
        )
        if parsed and is_money_token:
            amount_hits.append((w, parsed[0], parsed[1]))
        else:
            non_amount.append(w)

    if not amount_hits:
        return None, None, None, False, non_amount

    amount: float | None = None
    kind: str | None = None
    balance_after: float | None = None
    ambiguous = False

    if layout and (
        layout.debet_span is not None
        or layout.credit_span is not None
        or layout.amount_span is not None
        or layout.balance_span is not None
    ):
        remaining_hits = []
        for w, val, sign_kind in amount_hits:
            col = _classify_column(w, layout)
            if col == "balance":
                balance_after = -val if sign_kind == "expense" else val
            elif col == "debet":
                amount = val
                kind = "expense"
            elif col == "credit":
                amount = val
                kind = "income"
            elif col == "amount":
                amount = val
                kind = sign_kind
            else:
                remaining_hits.append((w, val, sign_kind))

        if amount is None and remaining_hits:
            # Take leftmost money token before balance
            remaining_hits.sort(key=lambda item: item[0].x0)
            w, val, sign_kind = remaining_hits[0]
            amount = val
            kind = sign_kind
            if len(remaining_hits) > 1 and balance_after is None:
                balance_after = -remaining_hits[-1][1] if remaining_hits[-1][2] == "expense" else remaining_hits[-1][1]
    else:
        amount_hits.sort(key=lambda item: item[0].x0)
        if len(amount_hits) == 1:
            _, amount, kind = amount_hits[0]
        elif len(amount_hits) == 2:
            # First right-aligned amount is transaction amount, far-right is balance
            _, amount, kind = amount_hits[0]
            _, bal_val, bal_kind = amount_hits[1]
            balance_after = -bal_val if bal_kind == "expense" else bal_val
        else:
            _, amount, kind = amount_hits[0]
            _, bal_val, bal_kind = amount_hits[-1]
            balance_after = -bal_val if bal_kind == "expense" else bal_val
            ambiguous = True

    return amount, kind, balance_after, ambiguous, non_amount


def _clean_transaction_block(
    first_words: list[PdfWord],
    continuation_lines: list[PdfLine],
    own_iban: str | None,
) -> dict[str, Any]:
    """Extract counterparty name, code, counterparty IBAN, and clean notes from a transaction block."""
    first_tokens = [w.text for w in first_words]
    tx_code: str | None = None
    if first_tokens and first_tokens[0].lower() in RABO_CODES:
        tx_code = first_tokens.pop(0).lower()

    counterparty_iban: str | None = None
    raw_lines = [" ".join(first_tokens).strip()] + [ln.text.strip() for ln in continuation_lines if ln.text.strip()]
    full_block = "\n".join(raw_lines)

    for m in IBAN_RE.finditer(full_block):
        cand = _normalize_iban(m.group(1))
        if own_iban and cand == own_iban:
            continue
        counterparty_iban = cand
        break

    # Remove own/counterparty IBAN from the primary name candidate line
    first_line_clean = " ".join(first_tokens).strip()
    ibans_to_strip = {x for x in (own_iban, counterparty_iban) if x}
    if ibans_to_strip:
        first_line_clean = IBAN_RE.sub(
            lambda m: "" if _normalize_iban(m.group(1)) in ibans_to_strip else m.group(0),
            first_line_clean,
        ).strip()

    # Check for labeled fields inside continuation lines (Naam:, Omschrijving:, etc.)
    labeled_name: str | None = None
    desc_parts: list[str] = []
    for ln_text in raw_lines[1:]:
        low = ln_text.lower()
        if low.startswith("naam:"):
            labeled_name = ln_text.split(":", 1)[1].strip()
        elif low.startswith(("omschrijving:", "mededeling:", "betalingskenmerk:")):
            val = ln_text.split(":", 1)[1].strip()
            if val:
                desc_parts.append(val)
        else:
            cleaned_ln = re.sub(
                r"\b(?:verwerkingsdatum|boekdatum|valutadatum)\s*:?\s*\d{2}[-/]\d{2}[-/]\d{4}\b",
                "",
                ln_text,
                flags=re.IGNORECASE,
            ).strip()
            if cleaned_ln:
                desc_parts.append(cleaned_ln)

    name = labeled_name or first_line_clean
    # Strip trailing Rabobank noise if it crept onto line 1
    name = re.sub(
        r"\s+(?:betaalautomaat|geldautomaat|verwerkingsdatum|pasnr\.?|pasnummer)\b.*$",
        "",
        name,
        flags=re.IGNORECASE,
    ).strip(" -|·")
    # Strip trailing 'EUR' or stray punctuation
    name = re.sub(r"\s+\bEUR\b$", "", name, flags=re.IGNORECASE).strip()

    if not name and desc_parts:
        name = desc_parts[0][:120]
    if name.lower() in ("rabobank", "rabo") and desc_parts:
        specific = [
            p
            for p in desc_parts
            if p.lower() not in ("kosten", "diverse boekingen") and not p.lower().startswith("periode ")
        ]
        if specific:
            name = f"{name} - {specific[0]}"
    if not name:
        name = "Rabobank boeking"

    notes_parts: list[str] = []
    if desc_parts:
        notes_parts.append(" · ".join(desc_parts))
    if counterparty_iban:
        notes_parts.append(f"Tegenrekening: {counterparty_iban}")
    if tx_code:
        notes_parts.append(f"Code: {tx_code}")

    return {
        "name": name[:140],
        "notes": " | ".join(notes_parts)[:500] if notes_parts else None,
        "raw_description": full_block,
        "counterparty_iban": counterparty_iban,
        "transaction_code": tx_code,
    }


def parse_rabobank_pdf(pdf_bytes: bytes) -> ParsedPdfResult:
    """Parse a Rabobank PDF statement or transaction overview into structured rows."""
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise ValueError("Ongeldig PDF-bestand: bestand begint niet met een PDF-header.")

    try:
        pdf = pdfplumber.open(io.BytesIO(pdf_bytes))
    except Exception as exc:
        raise ValueError(f"PDF kon niet worden geopend (mogelijk beschadigd of beveiligd): {exc}") from exc

    all_pages_text: list[str] = []
    pages_lines: list[list[PdfLine]] = []

    with pdf:
        if len(pdf.pages) == 0:
            raise ValueError("Het PDF-bestand bevat geen pagina's.")
        for page in pdf.pages:
            txt = page.extract_text() or ""
            all_pages_text.append(txt)
            words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            pages_lines.append(_group_words_into_lines(words))

    combined_text = "\n".join(all_pages_text)
    if not combined_text.strip():
        raise ValueError(
            "Deze PDF bevat geen leesbare tekst (waarschijnlijk een scan/afbeelding). "
            "Download het digitale PDF-overzicht rechtstreeks uit Rabo Online Bankieren of de Rabo App."
        )

    metadata = _extract_metadata(combined_text)
    own_iban = metadata.get("iban")
    warnings: list[str] = []

    raw_blocks: list[tuple[str, list[PdfWord], list[PdfLine], ColumnLayout | None]] = []
    last_layout: ColumnLayout | None = None

    for lines in pages_lines:
        detected = _detect_column_layout(lines)
        if detected is not None:
            layout = detected
            last_layout = detected
            skip_until_top = detected.header_bottom + 2
        else:
            layout = last_layout
            skip_until_top = -1.0

        current_date_tok: str | None = None
        current_first_words: list[PdfWord] = []
        current_cont: list[PdfLine] = []

        for line in lines:
            if skip_until_top >= 0 and line.top <= skip_until_top:
                continue
            txt = line.text.strip()
            if _is_footer_or_header_stop(txt):
                if current_date_tok:
                    raw_blocks.append((current_date_tok, current_first_words, current_cont, layout))
                    current_date_tok = None
                    current_first_words = []
                    current_cont = []
                continue

            start_hit = _match_line_start_date(line)
            if start_hit:
                if current_date_tok:
                    raw_blocks.append((current_date_tok, current_first_words, current_cont, layout))
                current_date_tok, current_first_words = start_hit
                current_cont = []
            elif current_date_tok:
                current_cont.append(line)

        if current_date_tok:
            raw_blocks.append((current_date_tok, current_first_words, current_cont, layout))

    transactions: list[dict[str, Any]] = []
    prev_balance: float | None = metadata.get("opening_balance")

    for _idx, (date_tok, first_words, cont_lines, layout) in enumerate(raw_blocks):
        row_warnings: list[str] = []
        # Search amounts on line 1 first, then fallback to continuation lines if amount wrapped
        amount, kind, balance_after, amt_ambig, clean_first_words = _extract_amounts_from_words(first_words, layout)
        clean_cont: list[PdfLine] = []
        for cl in cont_lines:
            if amount is None:
                c_amt, c_kind, c_bal, c_ambig, c_rest = _extract_amounts_from_words(cl.words, layout)
                if c_amt is not None:
                    amount, kind = c_amt, c_kind
                    if c_bal is not None:
                        balance_after = c_bal
                    amt_ambig = amt_ambig or c_ambig
                    if c_rest:
                        clean_cont.append(PdfLine(top=cl.top, words=c_rest))
                    continue
            clean_cont.append(cl)

        if amount is None:
            # Header/metadata date line that isn't actually a transaction
            continue

        details = _clean_transaction_block(clean_first_words, clean_cont, own_iban)
        try:
            iso_date, year_guessed = _resolve_date(date_tok, details["raw_description"], metadata)
        except ValueError as exc:
            row_warnings.append(str(exc))
            continue

        if year_guessed:
            row_warnings.append("Jaartal niet in PDF gevonden; huidig jaar gebruikt")
        if amt_ambig:
            row_warnings.append("Meerdere bedragen op één regel gevonden; controleer bedrag")

        # Resolve Af/Bij direction using running balance if sign/column wasn't explicit
        if kind is None:
            if prev_balance is not None and balance_after is not None:
                if abs((prev_balance - amount) - balance_after) <= 0.02:
                    kind = "expense"
                elif abs((prev_balance + amount) - balance_after) <= 0.02:
                    kind = "income"
            if kind is None:
                # Check textual hints in description
                low_desc = details["raw_description"].lower()
                if any(k in low_desc for k in ("salaris", "teruggave", "toeslag", "bijschrijving", "(bij)")):
                    kind = "income"
                else:
                    kind = "expense"
                row_warnings.append("Richting (Af/Bij) niet duidelijk in PDF; controleer Uitgave/Inkomst")

        if balance_after is not None:
            prev_balance = balance_after
        elif prev_balance is not None:
            prev_balance = round(prev_balance + amount if kind == "income" else prev_balance - amount, 2)

        transactions.append(
            {
                "row_index": len(transactions),
                "date": iso_date,
                "name": details["name"],
                "kind": kind,
                "amount": round(float(amount), 2),
                "notes": details["notes"],
                "raw_description": details["raw_description"],
                "counterparty_iban": details["counterparty_iban"],
                "transaction_code": details["transaction_code"],
                "balance_after": balance_after,
                "parse_warnings": row_warnings,
            }
        )

    if not transactions:
        raise ValueError(
            "Geen transacties herkend in dit PDF-bestand. Controleer of het een Rabobank rekeningafschrift "
            "of transactieoverzicht is."
        )

    # Verify opening -> closing balance if both exist
    open_bal = metadata.get("opening_balance")
    close_bal = metadata.get("closing_balance")
    balance_check_ok: bool | None = None
    balance_difference: float | None = None
    if open_bal is not None and close_bal is not None:
        net_delta = sum(t["amount"] if t["kind"] == "income" else -t["amount"] for t in transactions)
        expected_close = round(open_bal + net_delta, 2)
        diff = round(close_bal - expected_close, 2)
        balance_difference = diff
        balance_check_ok = abs(diff) <= 0.02
        if not balance_check_ok:
            warnings.append(
                f"Saldocontrole wijkt € {abs(diff):.2f} af (beginsaldo {open_bal:.2f} + mutaties = "
                f"{expected_close:.2f}, eindsaldo PDF = {close_bal:.2f}). Controleer onduidelijke regels."
            )

    metadata["balance_check_ok"] = balance_check_ok
    metadata["balance_difference"] = balance_difference
    metadata["parser_warnings"] = warnings

    return ParsedPdfResult(metadata=metadata, transactions=transactions, warnings=warnings)
