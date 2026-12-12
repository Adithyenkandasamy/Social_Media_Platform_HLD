"""FastAPI application factory."""

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.media import router as local_media_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.lifecycle import lifespan
from app.core.logging import configure_logging
from app.core.middleware import register_middleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.LOG_LEVEL)

    docs_url = None if resolved_settings.ENVIRONMENT == "production" else "/docs"
    redoc_url = None if resolved_settings.ENVIRONMENT == "production" else "/redoc"
    openapi_url = (
        None
        if resolved_settings.ENVIRONMENT == "production"
        else f"{resolved_settings.API_V1_PREFIX}/openapi.json"
    )

    app = FastAPI(
        title=resolved_settings.PROJECT_NAME,
        version=resolved_settings.APP_VERSION,
        description="Developer-focused social networking platform API.",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    register_middleware(app, resolved_settings)
    register_exception_handlers(app)

    # Central router registration
    app.include_router(health_router)
    if resolved_settings.STORAGE_PROVIDER == "local":
        app.include_router(local_media_router)
    app.include_router(api_v1_router, prefix=resolved_settings.API_V1_PREFIX)

    return app
