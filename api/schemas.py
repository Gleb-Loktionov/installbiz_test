from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from db.models import DownloadJobStatus


class DownloadJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: DownloadJobStatus
    started_at: datetime
    finished_at: datetime | None
    names_received_count: int
    files_downloaded_count: int
    next_retry_at: datetime | None
    last_error: str | None


class CalculationRequest(BaseModel):
    select_all: bool = False
    file_ids: list[UUID] = Field(default_factory=list)
    excluded_file_ids: list[UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_selection(self) -> "CalculationRequest":
        if self.select_all and self.file_ids:
            raise ValueError(
                "При выборе всех файлов file_ids должен быть пустым",
            )
        if not self.select_all and self.excluded_file_ids:
            raise ValueError(
                "Исключения допустимы только при выборе всех файлов",
            )
        if not self.select_all and not self.file_ids:
            raise ValueError("Не выбран ни один файл")
        return self


class FileStatisticsResponse(BaseModel):
    id: UUID
    name: str
    counts: dict[str, int]


class CalculationResponse(BaseModel):
    total: dict[str, int]
    files: list[FileStatisticsResponse]
