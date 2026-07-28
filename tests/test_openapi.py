from main import app


def test_openapi_contains_api_routes_but_not_html_pages() -> None:
    paths = app.openapi()["paths"]

    assert {path: set(operations) for path, operations in paths.items()} == {
        "/api/downloads": {"post"},
        "/api/downloads/current": {"get"},
        "/api/downloads/{job_id}/cancel": {"post"},
        "/api/calculations": {"post"},
        "/health": {"get"},
    }
