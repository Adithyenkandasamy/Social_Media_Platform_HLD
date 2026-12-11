"""Tests for central API v1 routing and OpenAPI schema."""

from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.factory import create_app


async def test_openapi_schema_served_under_api_v1(client: AsyncClient) -> None:
    """Verify OpenAPI schema is mounted under /api/v1/openapi.json."""
    response = await client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/health/live" in schema["paths"]
    assert "/health/ready" in schema["paths"]


async def test_unknown_api_v1_route_returns_structured_404(client: AsyncClient) -> None:
    """Verify unknown routes under /api/v1 return structured 404 JSON."""
    response = await client.get("/api/v1/nonexistent")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_404"
    assert "request_id" in body["error"]


async def test_custom_router_registered_under_v1_prefix(test_settings: Settings) -> None:
    """Verify routers included on api_v1_router are accessible under /api/v1."""
    app: FastAPI = create_app(settings=test_settings)
    sample_router = APIRouter()

    @sample_router.get("/_probe")
    async def probe() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(sample_router, prefix=test_settings.API_V1_PREFIX)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        response = await ac.get("/api/v1/_probe")
        assert response.status_code == 200
        assert response.json() == {"ok": True}
