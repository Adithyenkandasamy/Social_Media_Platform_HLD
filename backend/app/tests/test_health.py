"""Tests for liveness and readiness health endpoints."""

from unittest.mock import AsyncMock, MagicMock, patch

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


async def test_readiness_returns_200_when_both_dependencies_healthy(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    """GET /health/ready returns 200 when both PostgreSQL and Redis are healthy."""
    app.state.db_engine = MagicMock()
    app.state.redis_client = MagicMock()

    with (
        patch(
            "app.api.health.check_database_health",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.api.health.check_redis_health",
            new=AsyncMock(return_value=True),
        ),
    ):
        response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": "healthy",
            "redis": "healthy",
        },
    }


async def test_readiness_returns_503_when_postgres_unavailable(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    """GET /health/ready returns 503 and identifies PostgreSQL as unhealthy."""
    app.state.db_engine = MagicMock()
    app.state.redis_client = MagicMock()

    with (
        patch(
            "app.api.health.check_database_health",
            new=AsyncMock(return_value=False),
        ),
        patch(
            "app.api.health.check_redis_health",
            new=AsyncMock(return_value=True),
        ),
    ):
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {
            "database": "unhealthy",
            "redis": "healthy",
        },
    }


async def test_readiness_returns_503_when_redis_unavailable(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    """GET /health/ready returns 503 and identifies Redis as unhealthy."""
    app.state.db_engine = MagicMock()
    app.state.redis_client = MagicMock()

    with (
        patch(
            "app.api.health.check_database_health",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.api.health.check_redis_health",
            new=AsyncMock(return_value=False),
        ),
    ):
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {
            "database": "healthy",
            "redis": "unhealthy",
        },
    }
