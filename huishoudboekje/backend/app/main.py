"""FastAPI entrypoint with background Home Assistant sync loop and Ingress-compatible static SPA."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import AppConfig, load_config
from .database import Database
from .ha_client import HomeAssistantBridge
from .routers import accounts, analytics, categories, ha, recurring, settings, transactions

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
_LOGGER = logging.getLogger(__name__)


async def _sync_loop(bridge: HomeAssistantBridge) -> None:
    while True:
        try:
            await bridge.full_sync()
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.warning("Background sync error: %s", err)
        interval = bridge.get_effective_settings()["sync_interval_seconds"]
        await asyncio.sleep(interval)


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config or load_config()
    db = Database(cfg.db_path)
    bridge = HomeAssistantBridge(cfg, db)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _LOGGER.info(
            "Starting Huishoudboekje (db=%s, static_dir=%s, ha_configured=%s)",
            cfg.db_path,
            cfg.static_dir,
            bridge.is_configured,
        )
        # Initial sensor list computation (works even offline/outside HA)
        sync_res = await bridge.full_sync()
        _LOGGER.info("Initial HA sync result: %s", sync_res)
        task = asyncio.create_task(_sync_loop(bridge))
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Home Assistant Huishoudboekje", version="1.0.0", lifespan=lifespan)
    app.state.config = cfg
    app.state.db = db
    app.state.ha = bridge

    app.include_router(accounts.router)
    app.include_router(categories.router)
    app.include_router(recurring.router)
    app.include_router(transactions.router)
    app.include_router(analytics.router)
    app.include_router(ha.router)
    app.include_router(settings.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "ha_connected": bridge.connected}

    static_dir: Path | None = cfg.static_dir
    if static_dir and static_dir.is_dir():
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/")
        def serve_root() -> FileResponse:
            return FileResponse(static_dir / "index.html")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (static_dir / full_path).resolve()
            if full_path and candidate.is_file() and static_dir.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(static_dir / "index.html")

    return app


app = create_app()
