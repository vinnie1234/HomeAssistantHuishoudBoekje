"""Transactions, virtual occurrence overrides, and CSV import/export endpoints."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from ..csv_utils import export_transactions_csv, extract_csv_transactions, parse_csv_preview
from ..database import Database, new_id, now_iso
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..import_matcher import match_imported_transactions
from ..ledger import build_period_entries, effective_rule_amount
from ..models import TransactionCreate, TransactionKind, TransactionOut, TransactionStatus, TransactionUpdate
from ..rabobank_pdf import parse_rabobank_pdf
from ..recurrence import current_month_key, occurrences_in_range

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


class OccurrenceOverrideRequest(BaseModel):
    recurring_rule_id: str
    occurrence_date: str
    status: TransactionStatus = "booked"
    amount: float | None = Field(default=None, ge=0.0)
    date: str | None = None
    notes: str | None = None


class CsvPreviewRequest(BaseModel):
    content: str


class CsvImportRequest(BaseModel):
    content: str
    account_id: str
    date_col: str
    name_col: str
    amount_col: str
    direction_col: str | None = None
    notes_col: str | None = None
    default_category_id: str | None = None


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    account_id: str | None = None,
    person_id: str | None = None,
    category_id: str | None = None,
    kind: str | None = None,
    search: str | None = None,
    include_skipped: bool = False,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> list[dict[str, Any]]:
    settings = ha.get_effective_settings()
    mk = month or current_month_key(date.today(), settings["month_start_day"])

    with db.session() as conn:
        data = build_period_entries(
            conn, mk, month_start_day=settings["month_start_day"], include_skipped=include_skipped
        )
        accounts = {a["id"]: a for a in data["accounts"]}

    entries = data["entries"]
    if account_id:
        entries = [e for e in entries if e["account_id"] == account_id or e.get("to_account_id") == account_id]
    if person_id:
        matching_accounts = {
            aid for aid, a in accounts.items() if any(p["person_id"] == person_id for p in a["persons"])
        }
        entries = [
            e
            for e in entries
            if (e["account_id"] in matching_accounts or e.get("to_account_id") in matching_accounts)
            and (e.get("person_id") is None or e.get("person_id") == person_id)
        ]
    if category_id:
        entries = [e for e in entries if e.get("category_id") == category_id]
    if kind:
        entries = [e for e in entries if e["kind"] == kind]
    if search:
        q = search.strip().lower()
        entries = [
            e
            for e in entries
            if q in (e["name"] or "").lower()
            or q in (e.get("notes") or "").lower()
            or q in (e.get("category_name") or "").lower()
            or q in (e.get("account_name") or "").lower()
        ]
    return entries


@router.post("", response_model=TransactionOut, status_code=201)
def create_transaction(
    payload: TransactionCreate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    tx_id = new_id()
    now = now_iso()
    with db.session() as conn:
        acc = conn.execute("SELECT name FROM accounts WHERE id = ?", (payload.account_id,)).fetchone()
        if not acc:
            raise HTTPException(status_code=400, detail="Rekening niet gevonden")
        conn.execute(
            """
            INSERT INTO transactions (
                id, date, name, kind, amount, account_id, to_account_id, category_id,
                person_id, recurring_rule_id, occurrence_date, source, entity_id, status, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tx_id,
                payload.date,
                payload.name.strip(),
                payload.kind,
                round(payload.amount, 2),
                payload.account_id,
                payload.to_account_id or None,
                payload.category_id or None,
                payload.person_id or None,
                payload.recurring_rule_id or None,
                payload.occurrence_date or None,
                payload.source,
                payload.entity_id or None,
                payload.status,
                payload.notes,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        result = {**dict(row), "is_virtual": False, "account_name": acc["name"]}
    background_tasks.add_task(ha.publish_sensors)
    return result


@router.post("/override", response_model=TransactionOut)
def override_occurrence(
    payload: OccurrenceOverrideRequest,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    """Confirm, edit, or skip a single occurrence of a recurring rule."""
    now = now_iso()
    with db.session() as conn:
        rule = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (payload.recurring_rule_id,)).fetchone()
        if not rule:
            raise HTTPException(status_code=404, detail="Terugkerende post niet gevonden")
        rule_d = dict(rule)
        existing = conn.execute(
            "SELECT * FROM transactions WHERE recurring_rule_id = ? AND occurrence_date = ?",
            (payload.recurring_rule_id, payload.occurrence_date),
        ).fetchone()
        amt = round(payload.amount, 2) if payload.amount is not None else effective_rule_amount(rule_d)
        tx_date = payload.date or payload.occurrence_date

        if existing:
            conn.execute(
                """
                UPDATE transactions
                SET status = ?, amount = ?, date = ?, notes = COALESCE(?, notes)
                WHERE id = ?
                """,
                (payload.status, amt, tx_date, payload.notes, existing["id"]),
            )
            tx_id = existing["id"]
        else:
            tx_id = new_id()
            conn.execute(
                """
                INSERT INTO transactions (
                    id, date, name, kind, amount, account_id, to_account_id, category_id,
                    person_id, recurring_rule_id, occurrence_date, source, entity_id, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'recurring', ?, ?, ?, ?)
                """,
                (
                    tx_id,
                    tx_date,
                    rule_d["name"],
                    rule_d["kind"],
                    amt,
                    rule_d["account_id"],
                    rule_d.get("to_account_id"),
                    rule_d.get("category_id"),
                    rule_d.get("person_id"),
                    rule_d["id"],
                    payload.occurrence_date,
                    rule_d.get("entity_id"),
                    payload.status,
                    payload.notes if payload.notes is not None else rule_d.get("notes"),
                    now,
                ),
            )
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        result = {**dict(row), "is_virtual": False}
    background_tasks.add_task(ha.publish_sensors)
    return result


@router.put("/{tx_id}", response_model=TransactionOut)
def update_transaction(
    tx_id: str,
    payload: TransactionUpdate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    with db.session() as conn:
        existing = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Transactie niet gevonden")
        data = payload.model_dump(exclude_unset=True)
        for fk in ("to_account_id", "category_id", "person_id"):
            if fk in data and data[fk] == "":
                data[fk] = None
        if "amount" in data and data["amount"] is not None:
            data["amount"] = round(float(data["amount"]), 2)
        if data:
            assignments = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE transactions SET {assignments} WHERE id = ?", [*data.values(), tx_id])
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        result = {**dict(row), "is_virtual": False}
    background_tasks.add_task(ha.publish_sensors)
    return result


@router.delete("/{tx_id}", status_code=204)
def delete_transaction(
    tx_id: str,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> None:
    with db.session() as conn:
        res = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Transactie niet gevonden")
    background_tasks.add_task(ha.publish_sensors)


@router.get("/export.csv")
def export_csv(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> Response:
    settings = ha.get_effective_settings()
    mk = month or current_month_key(date.today(), settings["month_start_day"])
    with db.session() as conn:
        data = build_period_entries(conn, mk, month_start_day=settings["month_start_day"])
    csv_text = "\ufeff" + export_transactions_csv(data["entries"])
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="huishoudboekje-{mk}.csv"'},
    )


@router.post("/import/preview")
def preview_csv(payload: CsvPreviewRequest = Body(...)) -> dict[str, Any]:
    return parse_csv_preview(payload.content)


@router.post("/import/commit")
def commit_csv_import(
    payload: CsvImportRequest,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, int]:
    rows = extract_csv_transactions(
        payload.content,
        date_col=payload.date_col,
        name_col=payload.name_col,
        amount_col=payload.amount_col,
        direction_col=payload.direction_col,
        notes_col=payload.notes_col,
        account_id=payload.account_id,
        default_category_id=payload.default_category_id,
    )
    now = now_iso()
    with db.session() as conn:
        acc = conn.execute("SELECT 1 FROM accounts WHERE id = ?", (payload.account_id,)).fetchone()
        if not acc:
            raise HTTPException(status_code=400, detail="Rekening niet gevonden")
        for r in rows:
            conn.execute(
                """
                INSERT INTO transactions (
                    id, date, name, kind, amount, account_id, category_id, source, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'csv_import', 'booked', ?, ?)
                """,
                (
                    new_id(),
                    r["date"],
                    r["name"],
                    r["kind"],
                    r["amount"],
                    r["account_id"],
                    r["category_id"],
                    r["notes"],
                    now,
                ),
            )
    background_tasks.add_task(ha.publish_sensors)
    return {"imported": len(rows)}


MAX_PDF_BYTES = 25 * 1024 * 1024


class PdfMatchRequest(BaseModel):
    account_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] = Field(default_factory=list)


class PdfCommitItem(BaseModel):
    action: Literal["import", "skip", "match_recurring", "update_existing"] = "import"
    date: str
    name: str = Field(min_length=1, max_length=140)
    kind: TransactionKind = "expense"
    amount: float = Field(ge=0.0)
    account_id: str | None = None
    to_account_id: str | None = None
    category_id: str | None = None
    person_id: str | None = None
    notes: str | None = None
    recurring_rule_id: str | None = None
    occurrence_date: str | None = None
    existing_transaction_id: str | None = None


class PdfImportCommitRequest(BaseModel):
    account_id: str
    iban_last4: str | None = None
    save_iban_last4: bool = False
    items: list[PdfCommitItem] = Field(default_factory=list)


@router.post("/import/pdf/preview")
async def preview_pdf_import(
    file: UploadFile = File(...),
    account_id: str | None = Form(default=None),
    db: Database = Depends(get_db),
) -> dict[str, Any]:
    pdf_bytes = await file.read()
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF-bestand is groter dan 25 MB.")
    try:
        parsed = parse_rabobank_pdf(pdf_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with db.session() as conn:
        matched = match_imported_transactions(
            conn,
            parsed.transactions,
            account_id=account_id or None,
            metadata=parsed.metadata,
        )

    return {
        "file_name": file.filename or "rabobank.pdf",
        "metadata": parsed.metadata,
        "parsed_items": parsed.transactions,
        **matched,
    }


@router.post("/import/pdf/match")
def recheck_pdf_matches(
    payload: PdfMatchRequest,
    db: Database = Depends(get_db),
) -> dict[str, Any]:
    with db.session() as conn:
        return match_imported_transactions(
            conn,
            payload.items,
            account_id=payload.account_id,
            metadata=payload.metadata,
        )


@router.post("/import/pdf/commit")
def commit_pdf_import(
    payload: PdfImportCommitRequest,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, int]:
    now = now_iso()
    imported = 0
    matched_recurring = 0
    updated = 0
    skipped = 0

    with db.session() as conn:
        main_acc = conn.execute("SELECT * FROM accounts WHERE id = ?", (payload.account_id,)).fetchone()
        if not main_acc:
            raise HTTPException(status_code=400, detail="Rekening niet gevonden")

        if payload.save_iban_last4 and payload.iban_last4 and not (main_acc["iban_last4"] or "").strip():
            clean_last4 = "".join(ch for ch in payload.iban_last4 if ch.isdigit())[-4:]
            if clean_last4:
                conn.execute("UPDATE accounts SET iban_last4 = ? WHERE id = ?", (clean_last4, payload.account_id))

        for item in payload.items:
            if item.action == "skip":
                skipped += 1
                continue

            item_acc_id = item.account_id or payload.account_id
            acc_exists = conn.execute("SELECT 1 FROM accounts WHERE id = ?", (item_acc_id,)).fetchone()
            if not acc_exists:
                item_acc_id = payload.account_id

            to_acc_id = item.to_account_id or None
            if item.kind != "transfer":
                to_acc_id = None
            elif to_acc_id:
                to_exists = conn.execute("SELECT 1 FROM accounts WHERE id = ?", (to_acc_id,)).fetchone()
                if not to_exists:
                    to_acc_id = None

            cat_id = None if item.kind == "transfer" else (item.category_id or None)
            per_id = item.person_id or None
            amt = round(float(item.amount), 2)

            if item.action == "match_recurring" and item.recurring_rule_id:
                rule = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (item.recurring_rule_id,)).fetchone()
                if rule:
                    rule_d = dict(rule)
                    occ_date = item.occurrence_date
                    if not occ_date:
                        # Resolve nearest occurrence around item.date if user manually linked a rule
                        tx_d = date.fromisoformat(item.date)
                        cands = occurrences_in_range(rule_d, tx_d - timedelta(days=7), tx_d + timedelta(days=7))
                        occ_date = min(cands, key=lambda d: abs((d - tx_d).days)).isoformat() if cands else item.date
                    existing_occ = conn.execute(
                        "SELECT * FROM transactions WHERE recurring_rule_id = ? AND occurrence_date = ?",
                        (item.recurring_rule_id, occ_date),
                    ).fetchone()
                    if existing_occ:
                        conn.execute(
                            """
                            UPDATE transactions
                            SET status = 'booked', amount = ?, date = ?,
                                notes = COALESCE(?, notes),
                                category_id = COALESCE(?, category_id),
                                person_id = COALESCE(?, person_id)
                            WHERE id = ?
                            """,
                            (amt, item.date, item.notes, cat_id, per_id, existing_occ["id"]),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO transactions (
                                id, date, name, kind, amount, account_id, to_account_id, category_id,
                                person_id, recurring_rule_id, occurrence_date, source, entity_id,
                                status, notes, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pdf_import', ?, 'booked', ?, ?)
                            """,
                            (
                                new_id(),
                                item.date,
                                item.name.strip() or rule_d["name"],
                                rule_d["kind"],
                                amt,
                                rule_d["account_id"],
                                rule_d.get("to_account_id"),
                                cat_id if cat_id is not None else rule_d.get("category_id"),
                                per_id if per_id is not None else rule_d.get("person_id"),
                                rule_d["id"],
                                occ_date,
                                rule_d.get("entity_id"),
                                item.notes if item.notes is not None else rule_d.get("notes"),
                                now,
                            ),
                        )
                    matched_recurring += 1
                    continue

            if item.action == "update_existing" and item.existing_transaction_id:
                existing_tx = conn.execute(
                    "SELECT * FROM transactions WHERE id = ?", (item.existing_transaction_id,)
                ).fetchone()
                if existing_tx:
                    conn.execute(
                        """
                        UPDATE transactions
                        SET status = 'booked',
                            amount = ?,
                            date = ?,
                            notes = COALESCE(?, notes),
                            category_id = COALESCE(?, category_id),
                            person_id = COALESCE(?, person_id)
                        WHERE id = ?
                        """,
                        (amt, item.date, item.notes, cat_id, per_id, existing_tx["id"]),
                    )
                    updated += 1
                    continue

            conn.execute(
                """
                INSERT INTO transactions (
                    id, date, name, kind, amount, account_id, to_account_id, category_id,
                    person_id, source, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pdf_import', 'booked', ?, ?)
                """,
                (
                    new_id(),
                    item.date,
                    item.name.strip(),
                    item.kind,
                    amt,
                    item_acc_id,
                    to_acc_id,
                    cat_id,
                    per_id,
                    item.notes,
                    now,
                ),
            )
            imported += 1

    background_tasks.add_task(ha.publish_sensors)
    return {
        "imported": imported,
        "matched_recurring": matched_recurring,
        "updated": updated,
        "skipped": skipped,
    }
