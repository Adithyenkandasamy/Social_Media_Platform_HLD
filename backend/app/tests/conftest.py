"""Shared Pytest fixtures for backend foundation tests."""

from collections.abc import AsyncIterator

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import Settings
from app.factory import create_app


@pytest.fixture()
def test_settings() -> Settings:
    """Provide isolated test settings without reading host .env files."""
    return Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=True,
        LOG_LEVEL="DEBUG",
        CORS_ORIGINS=["http://localhost:3000"],
    )


@pytest.fixture()
def app(test_settings: Settings) -> FastAPI:
    """Create a fresh FastAPI application instance per test."""
    return create_app(settings=test_settings)


@pytest.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Provide an async HTTPX client bound to the test FastAPI app."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
