"""Liveness and readiness health check endpoints."""

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.infrastructure.database import check_database_health
from app.infrastructure.redis import check_redis_health

router = APIRouter(prefix="/health", tags=["health"])


class LivenessResponse(BaseModel):
    """Schema for process liveness probe."""

    status: str


class ReadinessChecks(BaseModel):
    """Individual dependency readiness statuses."""

    database: str
    redis: str


class ReadinessResponse(BaseModel):
    """Schema for service readiness probe."""

    status: str
    checks: ReadinessChecks


@router.get(
    "/live",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness probe",
)
async def liveness_check() -> LivenessResponse:
    """Confirm the application process is running."""
    return LivenessResponse(status="alive")


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
    },
    summary="Readiness probe",
)
async def readiness_check(request: Request) -> JSONResponse:
    """Verify PostgreSQL and Redis connectivity before accepting traffic."""
    db_engine = getattr(request.app.state, "db_engine", None)
    redis_client = getattr(request.app.state, "redis_client", None)

    if db_engine is None:
        db_status = "not_configured"
    else:
        db_status = "healthy" if await check_database_health(db_engine) else "unhealthy"

    if redis_client is None:
        redis_status = "not_configured"
    else:
        redis_status = "healthy" if await check_redis_health(redis_client) else "unhealthy"

    is_ready = db_status == "healthy" and redis_status == "healthy"
    payload = ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        checks=ReadinessChecks(database=db_status, redis=redis_status),
    )
    http_status = (
        status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump())
