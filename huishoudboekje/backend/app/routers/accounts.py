"""Accounts and household persons endpoints."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..database import Database, new_id, now_iso
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..ledger import fetch_accounts_with_persons
from ..models import AccountCreate, AccountOut, AccountPersonLink, AccountUpdate, PersonCreate, PersonOut

router = APIRouter(prefix="/api", tags=["accounts"])


def _replace_account_persons(conn, account_id: str, persons: list[AccountPersonLink]) -> None:
    conn.execute("DELETE FROM account_persons WHERE account_id = ?", (account_id,))
    if not persons:
        return
    # Deduplicate by person_id keeping last share_percentage
    dedup = {p.person_id: p.share_percentage for p in persons}
    for pid, share in dedup.items():
        exists = conn.execute("SELECT 1 FROM persons WHERE id = ?", (pid,)).fetchone()
        if not exists:
            raise HTTPException(status_code=400, detail=f"Persoon {pid} bestaat niet")
        conn.execute(
            "INSERT INTO account_persons (account_id, person_id, share_percentage) VALUES (?, ?, ?)",
            (account_id, pid, share),
        )


@router.get("/persons", response_model=list[PersonOut])
def list_persons(db: Database = Depends(get_db)) -> list[dict]:
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM persons ORDER BY is_ha_person DESC, name ASC").fetchall()
        return [{**dict(r), "is_ha_person": bool(r["is_ha_person"])} for r in rows]


@router.post("/persons", response_model=PersonOut, status_code=201)
def create_person(payload: PersonCreate, db: Database = Depends(get_db)) -> dict:
    pid = payload.entity_id or f"manual:{new_id()}"
    now = now_iso()
    with db.session() as conn:
        existing = conn.execute("SELECT id FROM persons WHERE id = ?", (pid,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Persoon bestaat al")
        conn.execute(
            """
            INSERT INTO persons (id, name, entity_id, avatar_url, is_ha_person, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                pid,
                payload.name.strip(),
                payload.entity_id,
                payload.avatar_url,
                1 if payload.entity_id else 0,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM persons WHERE id = ?", (pid,)).fetchone()
        return {**dict(row), "is_ha_person": bool(row["is_ha_person"])}


@router.delete("/persons/{person_id}", status_code=204)
def delete_person(person_id: str, db: Database = Depends(get_db)) -> None:
    with db.session() as conn:
        res = conn.execute("DELETE FROM persons WHERE id = ? AND is_ha_person = 0", (person_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Handmatige persoon niet gevonden")


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Database = Depends(get_db), ha: HomeAssistantBridge = Depends(get_ha)) -> list[dict]:
    with db.session() as conn:
        return fetch_accounts_with_persons(conn, live_states=ha.numeric_values)


@router.post("/accounts", response_model=AccountOut, status_code=201)
def create_account(
    payload: AccountCreate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    acc_id = new_id()
    now = now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO accounts (
                id, name, account_type, iban_last4, color, icon, initial_balance,
                balance_entity_id, is_archived, sort_order, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                acc_id,
                payload.name.strip(),
                payload.account_type,
                payload.iban_last4,
                payload.color,
                payload.icon,
                payload.initial_balance,
                payload.balance_entity_id or None,
                1 if payload.is_archived else 0,
                payload.sort_order,
                now,
            ),
        )
        _replace_account_persons(conn, acc_id, payload.persons)
        accounts = fetch_accounts_with_persons(conn, live_states=ha.numeric_values)
        created = next(a for a in accounts if a["id"] == acc_id)
    background_tasks.add_task(ha.publish_sensors)
    return created


@router.put("/accounts/{account_id}", response_model=AccountOut)
def update_account(
    account_id: str,
    payload: AccountUpdate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    with db.session() as conn:
        existing = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Rekening niet gevonden")
        data = payload.model_dump(exclude_unset=True)
        persons = data.pop("persons", None)
        if "is_archived" in data:
            data["is_archived"] = 1 if data["is_archived"] else 0
        if "balance_entity_id" in data and data["balance_entity_id"] == "":
            data["balance_entity_id"] = None
        if data:
            assignments = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE accounts SET {assignments} WHERE id = ?", [*data.values(), account_id])
        if persons is not None:
            links = [AccountPersonLink(**p) if isinstance(p, dict) else p for p in persons]
            _replace_account_persons(conn, account_id, links)
        accounts = fetch_accounts_with_persons(conn, live_states=ha.numeric_values)
        updated = next(a for a in accounts if a["id"] == account_id)
    background_tasks.add_task(ha.publish_sensors)
    return updated


@router.delete("/accounts/{account_id}", status_code=204)
def delete_account(
    account_id: str,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> None:
    with db.session() as conn:
        res = conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Rekening niet gevonden")
    background_tasks.add_task(ha.publish_sensors)
