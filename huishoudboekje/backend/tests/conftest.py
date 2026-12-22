"""Shared pytest fixtures for Huishoudboekje backend tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import AppConfig
from app.database import Database
from app.ha_client import HomeAssistantBridge
from app.main import create_app


@pytest.fixture
def app_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        db_path=tmp_path / "test_huishoudboekje.db",
        static_dir=None,
        options_path=tmp_path / "options.json",
        supervisor_token=None,
        ha_url="",
        ha_token=None,
        publish_ha_sensors=False,
        sync_interval_seconds=60,
        currency="EUR",
        default_month_start_day=1,
    )


@pytest.fixture
def db(app_config: AppConfig) -> Database:
    return Database(app_config.db_path)


@pytest.fixture
def bridge(app_config: AppConfig, db: Database) -> HomeAssistantBridge:
    return HomeAssistantBridge(app_config, db)


@pytest.fixture
def client(app_config: AppConfig) -> TestClient:
    app = create_app(app_config)
    with TestClient(app) as c:
        yield c
