"""FastAPI application lifespan management for database and Redis resources."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from app.infrastructure.database import (
    check_database_health,
    create_db_engine,
    create_session_factory,
    dispose_db_engine,
)
from app.infrastructure.redis import (
    check_redis_health,
    close_redis_client,
    create_redis_client,
    create_redis_pool,
)

logger = logging.getLogger(__name__)


async def _cleanup_resources(app: FastAPI) -> None:
    """Release Redis and PostgreSQL resources cleanly if initialized."""
    redis_client = getattr(app.state, "redis_client", None)
    redis_pool = getattr(app.state, "redis_pool", None)
    if redis_client is not None and redis_pool is not None:
        try:
            await close_redis_client(redis_client, redis_pool)
        except Exception as exc:
            logger.warning("Error closing Redis client: %s", type(exc).__name__)
        finally:
            app.state.redis_client = None
            app.state.redis_pool = None

    db_engine = getattr(app.state, "db_engine", None)
    if db_engine is not None:
        try:
            await dispose_db_engine(db_engine)
        except Exception as exc:
            logger.warning("Error disposing database engine: %s", type(exc).__name__)
        finally:
            app.state.db_engine = None
            app.state.db_session_factory = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize PostgreSQL and Redis on startup and clean up on shutdown."""
    settings = app.state.settings
    logger.info(
        "Starting %s v%s (environment=%s)",
        settings.PROJECT_NAME,
        settings.APP_VERSION,
        settings.ENVIRONMENT,
    )

    app.state.db_engine = None
    app.state.db_session_factory = None
    app.state.redis_pool = None
    app.state.redis_client = None

    try:
        db_engine = create_db_engine(settings)
        app.state.db_engine = db_engine
        app.state.db_session_factory = create_session_factory(db_engine)

        redis_pool = create_redis_pool(settings)
        redis_client = create_redis_client(redis_pool)
        app.state.redis_pool = redis_pool
        app.state.redis_client = redis_client

        db_ok = await check_database_health(db_engine)
        if not db_ok:
            raise RuntimeError("PostgreSQL connectivity check failed during startup.")

        redis_ok = await check_redis_health(redis_client)
        if not redis_ok:
            raise RuntimeError("Redis connectivity check failed during startup.")

        logger.info("PostgreSQL and Redis connectivity verified.")
        yield
    finally:
        await _cleanup_resources(app)
        logger.info("Shutting down %s cleanly", settings.PROJECT_NAME)
