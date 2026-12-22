"""Categories and monthly budget endpoints."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..database import Database, new_id
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..models import CategoryCreate, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/api/categories", tags=["categories"])


@router.get("", response_model=list[CategoryOut])
def list_categories(db: Database = Depends(get_db)) -> list[dict]:
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM categories ORDER BY kind ASC, sort_order ASC, name ASC").fetchall()
        return [{**dict(r), "is_fixed_default": bool(r["is_fixed_default"])} for r in rows]


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(
    payload: CategoryCreate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    cid = f"cat_{new_id()}"
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO categories (id, name, kind, icon, color, monthly_budget, is_fixed_default, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                payload.name.strip(),
                payload.kind,
                payload.icon,
                payload.color,
                payload.monthly_budget,
                1 if payload.is_fixed_default else 0,
                payload.sort_order,
            ),
        )
        row = conn.execute("SELECT * FROM categories WHERE id = ?", (cid,)).fetchone()
    background_tasks.add_task(ha.publish_sensors)
    return {**dict(row), "is_fixed_default": bool(row["is_fixed_default"])}


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: str,
    payload: CategoryUpdate,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict:
    with db.session() as conn:
        existing = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Categorie niet gevonden")
        data = payload.model_dump(exclude_unset=True)
        if data.pop("clear_budget", False):
            data["monthly_budget"] = None
        if "is_fixed_default" in data:
            data["is_fixed_default"] = 1 if data["is_fixed_default"] else 0
        if data:
            assignments = ", ".join(f"{k} = ?" for k in data)
            conn.execute(f"UPDATE categories SET {assignments} WHERE id = ?", [*data.values(), category_id])
        row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    background_tasks.add_task(ha.publish_sensors)
    return {**dict(row), "is_fixed_default": bool(row["is_fixed_default"])}


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: str,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> None:
    with db.session() as conn:
        res = conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Categorie niet gevonden")
    background_tasks.add_task(ha.publish_sensors)
