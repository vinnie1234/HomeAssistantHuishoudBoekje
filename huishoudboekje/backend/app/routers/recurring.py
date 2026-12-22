"""Recurring rules (manual & Home Assistant entity-backed) endpoints."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..database import Database, new_id, now_iso
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..ledger import serialize_rule
from ..models import RecurringRuleCreate, RecurringRuleOut, RecurringRuleUpdate

router = APIRouter(prefix="/api/recurring", tags=["recurring"])


@router.get("", response_model=list[RecurringRuleOut])
def list_recurring_rules(db: Database = Depends(get_db)) -> list[dict]:
    today = date.today()
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM recurring_rules ORDER BY is_active DESC, kind ASC, name ASC").fetchall()
        return [serialize_rule(r, today) for r in rows]


@router.post("", response_model=RecurringRuleOut, status_code=201)
def create_recurring_rule(
    payload: RecurringRuleCreate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    if payload.source_type == "entity" and not payload.entity_id:
        raise HTTPException(status_code=400, detail="Kies een Home Assistant entity")

    rid = new_id()
    now = now_iso()
    initial_entity_val = (
        ha.numeric_values.get(payload.entity_id) if payload.source_type == "entity" and payload.entity_id else None
    )

    with db.session() as conn:
        acc = conn.execute("SELECT 1 FROM accounts WHERE id = ?", (payload.account_id,)).fetchone()
        if not acc:
            raise HTTPException(status_code=400, detail="Rekening niet gevonden")

        conn.execute(
            """
            INSERT INTO recurring_rules (
                id, name, kind, account_id, to_account_id, category_id, person_id,
                source_type, amount, entity_id, entity_mode, entity_multiplier, entity_offset,
                last_entity_value, last_entity_synced_at,
                frequency, interval, weekdays, monthly_mode, day_of_month, nth_week, nth_weekday,
                month_of_year, start_date, end_date, is_active, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rid,
                payload.name.strip(),
                payload.kind,
                payload.account_id,
                payload.to_account_id or None,
                payload.category_id or None,
                payload.person_id or None,
                payload.source_type,
                payload.amount,
                payload.entity_id or None,
                payload.entity_mode,
                payload.entity_multiplier,
                payload.entity_offset,
                initial_entity_val,
                now if initial_entity_val is not None else None,
                payload.frequency,
                payload.interval,
                json.dumps(payload.weekdays),
                payload.monthly_mode,
                payload.day_of_month,
                payload.nth_week,
                payload.nth_weekday,
                payload.month_of_year,
                payload.start_date,
                payload.end_date or None,
                1 if payload.is_active else 0,
                payload.notes,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rid,)).fetchone()
    if payload.source_type == "entity":
        ha.sync_entity_rules()
    background_tasks.add_task(ha.publish_sensors)
    with db.session() as conn:
        row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rid,)).fetchone()
        return serialize_rule(row, date.today())


@router.put("/{rule_id}", response_model=RecurringRuleOut)
def update_recurring_rule(
    rule_id: str,
    payload: RecurringRuleUpdate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    with db.session() as conn:
        existing = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Terugkerende post niet gevonden")
        data = payload.model_dump(exclude_unset=True)
        if "weekdays" in data and data["weekdays"] is not None:
            data["weekdays"] = json.dumps(data["weekdays"])
        if "is_active" in data:
            data["is_active"] = 1 if data["is_active"] else 0
        for nullable_fk in ("to_account_id", "category_id", "person_id", "entity_id", "end_date"):
            if nullable_fk in data and data[nullable_fk] == "":
                data[nullable_fk] = None
        if data:
            assignments = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE recurring_rules SET {assignments} WHERE id = ?", [*data.values(), rule_id])

    if payload.source_type == "entity" or payload.entity_id is not None:
        ha.sync_entity_rules()
    background_tasks.add_task(ha.publish_sensors)
    with db.session() as conn:
        row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
        return serialize_rule(row, date.today())


@router.delete("/{rule_id}", status_code=204)
def delete_recurring_rule(
    rule_id: str,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> None:
    with db.session() as conn:
        res = conn.execute("DELETE FROM recurring_rules WHERE id = ?", (rule_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Terugkerende post niet gevonden")
    background_tasks.add_task(ha.publish_sensors)
