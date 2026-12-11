"""Tests for centralized exception handling."""

from fastapi import APIRouter, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.factory import create_app


class _SamplePayload(BaseModel):
    count: int


def _build_error_test_app(settings: Settings) -> FastAPI:
    app = create_app(settings=settings)
    router = APIRouter()

    @router.get("/app-error")
    async def trigger_app_error() -> None:
        raise NotFoundError("Item was not found")

    @router.post("/validation-error")
    async def trigger_validation(payload: _SamplePayload) -> dict[str, int]:
        return {"count": payload.count}

    @router.get("/http-error")
    async def trigger_http_error() -> None:
        raise HTTPException(status_code=403, detail="Access denied")

    @router.get("/unexpected-error")
    async def trigger_unexpected_error() -> None:
        raise RuntimeError("sensitive internal db connection string")

    app.include_router(router, prefix="/_test")
    return app


async def test_app_error_response_shape(test_settings: Settings) -> None:
    """Verify AppError produces structured JSON with request_id."""
    app = _build_error_test_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.get("/_test/app-error", headers={"X-Request-ID": "req-123"})
        assert resp.status_code == 404
        assert resp.json() == {
            "error": {
                "code": "not_found",
                "message": "Item was not found",
                "request_id": "req-123",
            }
        }


async def test_validation_error_response_shape(test_settings: Settings) -> None:
    """Verify Pydantic RequestValidationError returns 422 with sanitized details."""
    app = _build_error_test_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.post("/_test/validation-error", json={"count": "not-an-int"})
        assert resp.status_code == 422
        body = resp.json()
        assert body["error"]["code"] == "validation_error"
        assert body["error"]["message"] == "Request validation failed"
        assert isinstance(body["error"]["details"], list)
        assert body["error"]["details"][0]["loc"] == ["body", "count"]


async def test_http_exception_response_shape(test_settings: Settings) -> None:
    """Verify Starlette/FastAPI HTTPException uses unified error shape."""
    app = _build_error_test_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.get("/_test/http-error")
        assert resp.status_code == 403
        body = resp.json()
        assert body["error"]["code"] == "http_403"
        assert body["error"]["message"] == "Access denied"


async def test_unexpected_exception_masks_internal_details(
    test_settings: Settings,
) -> None:
    """Verify unhandled exceptions return 500 without leaking internal messages."""
    app = _build_error_test_app(test_settings)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        resp = await ac.get("/_test/unexpected-error")
        assert resp.status_code == 500
        body = resp.json()
        assert body["error"]["code"] == "internal_server_error"
        assert "sensitive internal" not in resp.text
