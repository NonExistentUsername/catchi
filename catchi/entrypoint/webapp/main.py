from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from catchi.adapters.leaderboard import rebuild_if_needed
from catchi.config import settings
from catchi.entrypoint.webapp.deps import leaderboard, profiles_repository
from catchi.entrypoint.webapp.routers import admin as admin_router
from catchi.entrypoint.webapp.routers import cat as cat_router
from catchi.entrypoint.webapp.routers import leaderboard as leaderboard_router
from catchi.entrypoint.webapp.routers import memorial as memorial_router
from catchi.entrypoint.webapp.routers import profile as profile_router
from catchi.entrypoint.webapp.routers import shop as shop_router

logger = logging.getLogger(__name__)

WEBAPP_ROOT = Path(__file__).parent
STATIC_DIR = WEBAPP_ROOT / "static"
TEXTURES_DIR = WEBAPP_ROOT / "textures"


async def _cold_start_rebuild() -> None:
    # If the leaderboard hasn't been built since the backing store was last reset
    # (fresh boot or a flushed Redis), rebuild it once from cold storage. A built
    # board is a no-op and a cross-process lock keeps concurrent workers from all
    # scanning at once, so the index self-heals after a flush.
    try:
        count = await rebuild_if_needed(leaderboard, profiles_repository)
        if count is not None:
            logger.info("leaderboard: rebuilt from cold storage (%d players)", count)
    except Exception:  # noqa: BLE001 — a rebuild failure must not block startup
        logger.warning("leaderboard: cold-start rebuild failed", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Run the rebuild in the background so startup/readiness isn't blocked by a
    # large cold-storage scan; for very large datasets, prefer the offline
    # `scripts/rebuild_leaderboard.py` instead.
    task = asyncio.create_task(_cold_start_rebuild())
    try:
        yield
    finally:
        if not task.done():
            task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Catchi WebApp", version="0.1.0", lifespan=lifespan)

    app.include_router(profile_router.router)
    app.include_router(cat_router.router)
    app.include_router(leaderboard_router.router)
    app.include_router(memorial_router.router)
    app.include_router(shop_router.router)
    app.include_router(admin_router.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/textures", StaticFiles(directory=TEXTURES_DIR), name="textures")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run(
        "catchi.entrypoint.webapp.main:app",
        host=settings.webapp_host,
        port=settings.webapp_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
