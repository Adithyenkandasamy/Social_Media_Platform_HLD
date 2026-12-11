"""Tests for Request ID, timing, and CORS middleware."""

from httpx import AsyncClient


async def test_request_id_generated_when_missing(client: AsyncClient) -> None:
    """Middleware generates X-Request-ID and X-Process-Time headers."""
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert "x-request-id" in response.headers
    assert len(response.headers["x-request-id"]) == 32
    assert "x-process-time" in response.headers
    assert response.headers["x-process-time"].endswith("ms")


async def test_request_id_propagated_when_valid(client: AsyncClient) -> None:
    """Middleware echoes a valid client-supplied X-Request-ID."""
    response = await client.get(
        "/health/live",
        headers={"X-Request-ID": "trace-abc-123"},
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "trace-abc-123"


async def test_invalid_request_id_is_replaced(client: AsyncClient) -> None:
    """Middleware replaces malformed X-Request-ID values to prevent log injection."""
    response = await client.get(
        "/health/live",
        headers={"X-Request-ID": "bad\nvalue;with spaces"},
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"] != "bad\nvalue;with spaces"
    assert len(response.headers["x-request-id"]) == 32


async def test_cors_allows_configured_origin(client: AsyncClient) -> None:
    """CORS middleware returns Access-Control-Allow-Origin for allowed origins."""
    response = await client.options(
        "/health/live",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
