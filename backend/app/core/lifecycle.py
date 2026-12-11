"""FastAPI application lifespan management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and graceful shutdown lifecycle."""
    settings = app.state.settings
    logger.info(
        "Starting %s v%s (environment=%s)",
        settings.PROJECT_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )

    # Dependency readiness flags (database and Redis will be wired in Phase 4)
    app.state.database_configured = False
    app.state.redis_configured = False

    try:
        yield
    finally:
        logger.info("Shutting down %s cleanly", settings.PROJECT_NAME)
