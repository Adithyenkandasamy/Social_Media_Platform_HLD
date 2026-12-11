"""Tests for FastAPI application factory and lifespan management."""

from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import Settings
from app.core.lifecycle import lifespan
from app.factory import create_app


def test_create_app_metadata(app: FastAPI, test_settings: Settings) -> None:
    """Verify application factory configures metadata and settings state."""
    assert app.title == test_settings.PROJECT_NAME
    assert app.version == test_settings.APP_VERSION
    assert app.state.settings is test_settings
    assert app.docs_url == "/docs"
    assert app.redoc_url == "/redoc"


def test_create_app_hides_docs_in_production() -> None:
    """Verify OpenAPI and Swagger docs are disabled in production."""
    prod_settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        CORS_ORIGINS=["https://example.com"],
        JWT_SECRET_KEY="a" * 32,
        POSTGRES_PASSWORD="strong_prod_pg_password_123",
        REDIS_PASSWORD="strong_prod_redis_password_123",
    )
    prod_app = create_app(settings=prod_settings)
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None


async def test_lifespan_initializes_and_cleans_up_resources(app: FastAPI) -> None:
    """Verify lifespan initializes DB/Redis on startup and disposes on shutdown."""
    with (
        patch(
            "app.core.lifecycle.check_database_health",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.core.lifecycle.check_redis_health",
            new=AsyncMock(return_value=True),
        ),
    ):
        async with lifespan(app):
            assert app.state.db_engine is not None
            assert app.state.db_session_factory is not None
            assert app.state.redis_client is not None
            assert app.state.redis_pool is not None

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
                response = await ac.get("/health/live")
                assert response.status_code == 200

    assert app.state.db_engine is None
    assert app.state.db_session_factory is None
    assert app.state.redis_client is None
    assert app.state.redis_pool is None


async def test_lifespan_cleans_up_on_partial_startup_failure(app: FastAPI) -> None:
    """Verify resources are disposed even if startup connectivity check fails."""
    with (
        patch(
            "app.core.lifecycle.check_database_health",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "app.core.lifecycle.check_redis_health",
            new=AsyncMock(return_value=False),
        ),
    ):
        with pytest.raises(RuntimeError, match="Redis connectivity check failed"):
            async with lifespan(app):
                pass

    assert app.state.db_engine is None
    assert app.state.redis_client is None
    assert app.state.redis_pool is None
