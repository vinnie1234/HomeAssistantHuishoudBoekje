"""FastAPI dependency helpers for database and Home Assistant bridge access."""

from __future__ import annotations

from fastapi import Request

from .database import Database
from .ha_client import HomeAssistantBridge


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_ha(request: Request) -> HomeAssistantBridge:
    return request.app.state.ha
