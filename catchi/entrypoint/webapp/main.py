from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from catchi.config import settings
from catchi.entrypoint.webapp.routers import admin as admin_router
from catchi.entrypoint.webapp.routers import cat as cat_router
from catchi.entrypoint.webapp.routers import memorial as memorial_router
from catchi.entrypoint.webapp.routers import profile as profile_router
from catchi.entrypoint.webapp.routers import shop as shop_router


WEBAPP_ROOT = Path(__file__).parent
STATIC_DIR = WEBAPP_ROOT / "static"
TEXTURES_DIR = WEBAPP_ROOT / "textures"


def create_app() -> FastAPI:
    app = FastAPI(title="Catchi WebApp", version="0.1.0")

    app.include_router(profile_router.router)
    app.include_router(cat_router.router)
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
