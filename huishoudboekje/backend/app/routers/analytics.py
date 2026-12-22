"""Monthly dashboard summary and 12-month analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from ..database import Database
from ..deps import get_db, get_ha
from ..ha_client import HomeAssistantBridge
from ..ledger import compute_monthly_summary, compute_yearly_analytics
from ..recurrence import current_month_key

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/monthly")
def get_monthly_summary(
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    account_id: str | None = None,
    person_id: str | None = None,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    settings = ha.get_effective_settings()
    mk = month or current_month_key(date.today(), settings["month_start_day"])
    with db.session() as conn:
        return compute_monthly_summary(
            conn,
            mk,
            month_start_day=settings["month_start_day"],
            account_id=account_id,
            person_id=person_id,
            live_states=ha.numeric_values,
        )


@router.get("/yearly")
def get_yearly_analytics(
    end_month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    months: int = Query(default=12, ge=3, le=24),
    account_id: str | None = None,
    person_id: str | None = None,
    db: Database = Depends(get_db),
    ha: HomeAssistantBridge = Depends(get_ha),
) -> dict[str, Any]:
    settings = ha.get_effective_settings()
    mk = end_month or current_month_key(date.today(), settings["month_start_day"])
    with db.session() as conn:
        return compute_yearly_analytics(
            conn,
            mk,
            months_count=months,
            month_start_day=settings["month_start_day"],
            account_id=account_id,
            person_id=person_id,
        )
