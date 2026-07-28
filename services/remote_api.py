import logging
from collections.abc import Sequence

import httpx

from services.retry import parse_retry_after

REQUEST_TIMEOUT_SECONDS = 30.0
MAX_ZIP_BYTES = 5_000_000
RATE_LIMIT_COOLDOWN_SECONDS = 10.0
logger = logging.getLogger("uvicorn.error")


class RemoteApiError(RuntimeError):
    """Base error raised by the catalogue API client."""


class RetryableRemoteApiError(RemoteApiError):
    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None = None,
        user_message: str | None = None,
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.user_message = user_message


class NonRetryableRemoteApiError(RemoteApiError):
    """A remote error that should fail the current download job."""


class CatalogueApiClient:
    def __init__(
        self,
        http_client: httpx.AsyncClient,
        *,
        candidate_id: str | None = None,
    ) -> None:
        self._client = http_client
        self._headers = {"X-Candidate-Id": candidate_id} if candidate_id else {}

    async def get_names(self) -> list[str]:
        response = await self._request("GET", "/api/files/names")
        try:
            payload = response.json()
        except ValueError as error:
            raise NonRetryableRemoteApiError(
                "Ручка имён вернула невалидный JSON",
            ) from error

        if not isinstance(payload, dict):
            raise NonRetryableRemoteApiError(
                "Ручка имён вернула неожиданный формат данных",
            )

        names = payload.get("file_names")
        if not isinstance(names, list) or not all(
            isinstance(name, str) and name for name in names
        ):
            raise NonRetryableRemoteApiError(
                "Ручка имён вернула неожиданный формат данных",
            )

        return list(dict.fromkeys(names))

    async def download(self, names: Sequence[str]) -> bytes:
        if not 1 <= len(names) <= 3:
            raise ValueError("За один запрос можно скачать от одного до трёх файлов")

        response = await self._request(
            "POST",
            "/api/files/download",
            json={"file_names": list(names)},
        )
        if len(response.content) > MAX_ZIP_BYTES:
            raise NonRetryableRemoteApiError(
                "ZIP превышает допустимый размер ответа",
            )
        return response.content

    async def acknowledge(self, names: Sequence[str]) -> None:
        if not names:
            return
        await self._request(
            "POST",
            "/api/files/downloaded",
            json={"file_names": list(names)},
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: object | None = None,
    ) -> httpx.Response:
        try:
            response = await self._client.request(
                method,
                path,
                headers=self._headers,
                json=json,
            )
        except httpx.TransportError as error:
            raise RetryableRemoteApiError(
                "Не удалось подключиться к удалённому API "
                f"({self._client.base_url}). Проверьте REMOTE_API_BASE_URL",
            ) from error

        retry_after_header = response.headers.get("Retry-After")
        logger.info(
            "Remote API response: %s %s -> %s; Retry-After=%s",
            method,
            path,
            response.status_code,
            retry_after_header or "not provided",
        )

        retry_after = parse_retry_after(retry_after_header)
        if response.status_code == 429:
            retry_after = max(
                (retry_after or 0) + 1,
                RATE_LIMIT_COOLDOWN_SECONDS,
            )
            raise RetryableRemoteApiError(
                "Превышен лимит запросов удалённого API",
                retry_after=retry_after,
            )
        if response.status_code == 403 and retry_after is not None:
            raise RetryableRemoteApiError(
                "Удалённый API временно заблокировал клиента",
                retry_after=retry_after,
                user_message=(
                    "Удалённый API временно заблокировал запросы. "
                    "Сервис автоматически продолжит работу после окончания "
                    "блокировки — обычно это занимает до 30 минут."
                ),
            )
        if 500 <= response.status_code:
            raise RetryableRemoteApiError(
                f"Удалённый API вернул {response.status_code}",
                retry_after=retry_after,
            )
        if response.is_error:
            raise NonRetryableRemoteApiError(
                f"Удалённый API вернул {response.status_code} для {path}",
            )

        return response
