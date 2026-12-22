"""Home Assistant integration endpoints: entity discovery, avatar proxy, manual sync, and sensor status."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from ..database import Database
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge

router = APIRouter(prefix="/api/ha", tags=["home-assistant"])


@router.get("/entities")
async def list_ha_entities(
    refresh: bool = False,
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    if refresh or not ha.states_by_id:
        await ha.fetch_states()
    return {
        "connected": ha.connected,
        "error": ha.last_error,
        "entities": ha.list_candidate_entities(),
    }


@router.post("/sync")
async def trigger_sync(ha: HomeAssistantBridge = Depends(get_ha)) -> dict[str, Any]:
    return await ha.full_sync()


@router.get("/sensors")
def list_published_sensors(ha: HomeAssistantBridge = Depends(get_ha)) -> list[dict[str, Any]]:
    return ha.published_sensors


@router.get("/snapshots")
def list_entity_snapshots(db: Database = Depends(get_db)) -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.recurring_rule_id, r.name AS rule_name, r.entity_id, r.kind,
                   s.month_key, s.value, s.raw_state, s.updated_at
            FROM entity_monthly_snapshots s
            JOIN recurring_rules r ON r.id = s.recurring_rule_id
            ORDER BY s.month_key DESC, s.updated_at DESC
            LIMIT 100
            """
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/avatar/{entity_id}")
async def proxy_person_avatar(entity_id: str, ha: HomeAssistantBridge = Depends(get_ha)) -> Response:
    result = await ha.fetch_avatar(entity_id)
    if not result:
        raise HTTPException(status_code=404, detail="Geen avatar gevonden")
    content, media_type = result
    return Response(content=content, media_type=media_type, headers={"Cache-Control": "public, max-age=3600"})
