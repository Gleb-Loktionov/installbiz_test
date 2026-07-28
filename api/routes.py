from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas import (
    CalculationRequest,
    CalculationResponse,
    DownloadJobResponse,
)
from db.models import DownloadJob
from db.repositories import get_latest_job, list_files, selected_files
from db.session import get_session
from services.downloader import DownloadTaskManager
from services.statistics import FileContent, calculate_statistics

router = APIRouter()
templates = Jinja2Templates(
    directory=str(Path(__file__).resolve().parents[1] / "templates"),
)
NOVOSIBIRSK = ZoneInfo("Asia/Novosibirsk")
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 50
PAGINATION_WINDOW = 2


def format_nsk(value: datetime | None) -> str:
    if value is None:
        return "—"
    return value.astimezone(NOVOSIBIRSK).strftime("%d.%m.%Y %H:%M:%S")


def pagination_items(current_page: int, total_pages: int) -> list[int | None]:
    visible_pages = {
        1,
        total_pages,
        *range(
            max(1, current_page - PAGINATION_WINDOW),
            min(total_pages, current_page + PAGINATION_WINDOW) + 1,
        ),
    }
    items: list[int | None] = []
    previous_page: int | None = None

    for page_number in sorted(visible_pages):
        if previous_page is not None and page_number - previous_page > 1:
            items.append(None)
        items.append(page_number)
        previous_page = page_number

    return items


templates.env.filters["nsk_datetime"] = format_nsk


def get_download_manager(request: Request) -> DownloadTaskManager:
    return request.app.state.download_manager


SessionDependency = Annotated[AsyncSession, Depends(get_session)]
ManagerDependency = Annotated[DownloadTaskManager, Depends(get_download_manager)]


@router.get(
    "/",
    response_class=HTMLResponse,
    name="download_page",
    include_in_schema=False,
)
async def download_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="main.html",
        context={},
    )


@router.get(
    "/files",
    response_class=HTMLResponse,
    name="files_page",
    include_in_schema=False,
)
async def files_page(
    request: Request,
    session: SessionDependency,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> HTMLResponse:
    file_page = await list_files(session, page=page, page_size=page_size)
    if file_page.total and page > file_page.pages:
        page = file_page.pages
        file_page = await list_files(session, page=page, page_size=page_size)

    return templates.TemplateResponse(
        request=request,
        name="files_list.html",
        context={
            "file_page": file_page,
            "pagination_items": pagination_items(page, file_page.pages),
        },
    )


@router.post(
    "/api/downloads",
    response_model=DownloadJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_download(
    manager: ManagerDependency,
) -> DownloadJob:
    return await manager.start()


@router.get(
    "/api/downloads/current",
    response_model=DownloadJobResponse | None,
)
async def current_download(session: SessionDependency) -> DownloadJob | None:
    return await get_latest_job(session)


@router.post(
    "/api/downloads/{job_id}/cancel",
    response_model=DownloadJobResponse,
)
async def cancel_download(
    job_id: UUID,
    manager: ManagerDependency,
) -> DownloadJob:
    job = await manager.cancel(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Задача скачивания не найдена")
    return job


@router.post(
    "/api/calculations",
    response_model=CalculationResponse,
)
async def calculate(
    request_data: CalculationRequest,
    session: SessionDependency,
) -> dict[str, object]:
    files = await selected_files(
        session,
        select_all=request_data.select_all,
        file_ids=request_data.file_ids,
        excluded_file_ids=request_data.excluded_file_ids,
    )
    if not files:
        raise HTTPException(status_code=404, detail="Выбранные файлы не найдены")

    return calculate_statistics(
        FileContent(id=file.id, name=file.name, content=file.content) for file in files
    )
