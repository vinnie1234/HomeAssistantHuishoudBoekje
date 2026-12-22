"""Runtime configuration loaded from environment and Home Assistant Add-on options."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    db_path: Path
    static_dir: Path | None
    options_path: Path
    supervisor_token: str | None
    ha_url: str
    ha_token: str | None
    publish_ha_sensors: bool
    sync_interval_seconds: int
    currency: str
    default_month_start_day: int


def load_config() -> AppConfig:
    options_path = Path(os.environ.get("OPTIONS_PATH", "/data/options.json"))
    options: dict = {}
    if options_path.is_file():
        try:
            options = json.loads(options_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            options = {}

    supervisor_token = os.environ.get("SUPERVISOR_TOKEN") or None
    ha_url = os.environ.get("HA_URL") or ("http://supervisor/core/api" if supervisor_token else "")
    ha_token = os.environ.get("HA_TOKEN") or supervisor_token

    static_env = os.environ.get("STATIC_DIR")
    static_dir = Path(static_env) if static_env else None
    if static_dir is None or not static_dir.is_dir():
        for candidate in (
            Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
            Path("/app/static"),
        ):
            if candidate.is_dir():
                static_dir = candidate
                break

    default_db = "/data/huishoudboekje.db" if Path("/data").is_dir() else "./huishoudboekje.db"
    db_path = Path(os.environ.get("DB_PATH", default_db))

    return AppConfig(
        db_path=db_path,
        static_dir=static_dir,
        options_path=options_path,
        supervisor_token=supervisor_token,
        ha_url=ha_url.rstrip("/"),
        ha_token=ha_token,
        publish_ha_sensors=bool(options.get("publish_ha_sensors", True)),
        sync_interval_seconds=int(options.get("sync_interval_seconds", 60)),
        currency=str(options.get("currency", "EUR")),
        default_month_start_day=max(1, min(28, int(options.get("default_month_start_day", 1)))),
    )
