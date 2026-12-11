"""Tests for liveness and readiness health endpoints."""

from fastapi import FastAPI
from httpx import AsyncClient


async def test_liveness_returns_200(client: AsyncClient) -> None:
    """GET /health/live should return 200 with alive status."""
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


async def test_readiness_returns_503_when_dependencies_not_configured(
    client: AsyncClient,
) -> None:
    """GET /health/ready must not falsely report unconfigured dependencies as healthy."""
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {
            "database": "not_configured",
            "redis": "not_configured",
        },
    }


async def test_readiness_returns_200_when_dependencies_configured(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    """GET /health/ready returns 200 when all dependency checks pass."""
    app.state.database_configured = True
    app.state.redis_configured = True

    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": "healthy",
            "redis": "healthy",
        },
    }
