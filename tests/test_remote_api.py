import httpx
import pytest

from services.remote_api import CatalogueApiClient, RetryableRemoteApiError


@pytest.mark.asyncio
async def test_sends_candidate_header_and_configured_body() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/names"):
            return httpx.Response(200, json={"file_names": ["one.txt"]})
        return httpx.Response(200, content=b"zip")

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(
            http_client,
            candidate_id="candidate-42",
        )
        assert await client.get_names() == ["one.txt"]
        await client.download(["one.txt"])

    assert requests[0].headers["X-Candidate-Id"] == "candidate-42"
    assert requests[1].read() == b'{"file_names":["one.txt"]}'


@pytest.mark.asyncio
async def test_omits_candidate_header_when_id_is_not_configured() -> None:
    request_headers: httpx.Headers | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_headers
        request_headers = request.headers
        return httpx.Response(200, json={"file_names": []})

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(http_client)
        await client.get_names()

    assert request_headers is not None
    assert "X-Candidate-Id" not in request_headers


@pytest.mark.asyncio
async def test_turns_rate_limit_into_retryable_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "2"})

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(
            http_client,
            candidate_id="candidate",
        )
        with pytest.raises(RetryableRemoteApiError) as error:
            await client.get_names()

    assert error.value.retry_after == 10
    assert error.value.user_message is None


@pytest.mark.asyncio
async def test_exposes_temporary_block_message_for_ui() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"Retry-After": "1800"})

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(http_client, candidate_id="candidate")
        with pytest.raises(RetryableRemoteApiError) as error:
            await client.get_names()

    assert error.value.retry_after == 1800
    assert error.value.user_message is not None
    assert "30 минут" in error.value.user_message


@pytest.mark.asyncio
async def test_turns_server_error_into_retryable_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(http_client)
        with pytest.raises(RetryableRemoteApiError) as error:
            await client.get_names()

    assert error.value.retry_after is None


@pytest.mark.asyncio
async def test_turns_network_error_into_retryable_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection failed", request=request)

    async with httpx.AsyncClient(
        base_url="https://example.test",
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = CatalogueApiClient(http_client)
        with pytest.raises(RetryableRemoteApiError):
            await client.get_names()
