"""App settings and JSON backup export endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends

from ..database import Database
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..models import AppSettingsOut, AppSettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=AppSettingsOut)
def get_settings(db: Database = Depends(get_db), ha: HomeAssistantBridge = Depends(get_ha)) -> dict[str, Any]:
    eff = ha.get_effective_settings()
    with db.session() as conn:
        ha_persons = conn.execute("SELECT COUNT(*) FROM persons WHERE is_ha_person = 1").fetchone()[0]
    return {
        **eff,
        "ha_connected": ha.connected,
        "ha_persons_count": ha_persons,
        "published_sensors": ha.published_sensors,
    }


@router.put("", response_model=AppSettingsOut)
def update_settings(
    payload: AppSettingsUpdate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    if payload.currency is not None:
        db.set_setting("currency", payload.currency.strip().upper())
    if payload.month_start_day is not None:
        db.set_setting("month_start_day", str(payload.month_start_day))
    if payload.publish_ha_sensors is not None:
        db.set_setting("publish_ha_sensors", "1" if payload.publish_ha_sensors else "0")
    if payload.sync_interval_seconds is not None:
        db.set_setting("sync_interval_seconds", str(payload.sync_interval_seconds))
    if payload.track_balance is not None:
        db.set_setting("track_balance", "1" if payload.track_balance else "0")
    background_tasks.add_task(ha.publish_sensors)
    return get_settings(db=db, ha=ha)


@router.get("/backup")
def export_backup(db: Database = Depends(get_db)) -> dict[str, Any]:
    tables = (
        "persons",
        "accounts",
        "account_persons",
        "categories",
        "recurring_rules",
        "transactions",
        "entity_monthly_snapshots",
        "app_settings",
    )
    dump: dict[str, Any] = {}
    with db.session() as conn:
        for t in tables:
            rows = conn.execute(f"SELECT * FROM {t}").fetchall()
            dump[t] = [dict(r) for r in rows]
    return dump
