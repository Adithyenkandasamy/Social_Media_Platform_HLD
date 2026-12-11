"""Liveness and readiness health check endpoints."""

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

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
    """Verify downstream dependency readiness before accepting traffic."""
    db_configured = bool(getattr(request.app.state, "database_configured", False))
    redis_configured = bool(getattr(request.app.state, "redis_configured", False))

    db_status = "healthy" if db_configured else "not_configured"
    redis_status = "healthy" if redis_configured else "not_configured"
    is_ready = db_configured and redis_configured

    payload = ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        checks=ReadinessChecks(database=db_status, redis=redis_status),
    )
    http_status = (
        status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump())
