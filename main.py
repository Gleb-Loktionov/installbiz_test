from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from api.routes import router
from core.config import settings
from db.session import SessionFactory, engine
from services.downloader import DownloadService, DownloadTaskManager
from services.remote_api import REQUEST_TIMEOUT_SECONDS, CatalogueApiClient


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    http_client = httpx.AsyncClient(
        base_url=settings.remote_api_base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        follow_redirects=True,
    )
    api_client = CatalogueApiClient(
        http_client,
        candidate_id=settings.candidate_id,
    )
    download_service = DownloadService(
        SessionFactory,
        api_client,
    )
    download_manager = DownloadTaskManager(
        SessionFactory,
        download_service,
    )
    app.state.download_manager = download_manager

    try:
        yield
    finally:
        await download_manager.close()
        await http_client.aclose()
        await engine.dispose()


app = FastAPI(
    title="Сервис скачивания и анализа файлов",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    async with SessionFactory() as session:
        await session.execute(text("SELECT 1"))
    return {"status": "ok"}
