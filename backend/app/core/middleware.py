"""HTTP middleware for correlation IDs, request timing, and CORS."""

import logging
import re
import time
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.logging import request_id_ctx

logger = logging.getLogger(__name__)

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-_]{1,64}$")


class RequestIDMiddleware:
    """Attach a correlation ID to each request and echo it via X-Request-ID."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process ASGI request with a bound correlation ID."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        raw_id = headers.get(b"x-request-id", b"").decode("latin-1").strip()
        request_id = raw_id if _REQUEST_ID_PATTERN.match(raw_id) else uuid.uuid4().hex

        token = request_id_ctx.set(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers.append((b"x-request-id", request_id.encode("latin-1")))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id_ctx.reset(token)


class RequestTimingMiddleware:
    """Measure request processing duration and emit X-Process-Time header."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Measure elapsed time and log request summary without sensitive payloads."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status_code = 500

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                response_headers = list(message.get("headers", []))
                response_headers.append(
                    (b"x-process-time", f"{elapsed_ms:.2f}ms".encode("latin-1"))
                )
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            method = scope.get("method", "-")
            path = scope.get("path", "-")
            logger.info("%s %s -> %d (%.2fms)", method, path, status_code, elapsed_ms)


def register_middleware(app: FastAPI, settings: Settings) -> None:
    """Register CORS, timing, and request ID middleware on the FastAPI app."""
    # Starlette executes middleware in reverse registration order (LIFO).
    # Register CORS first, then timing, then RequestID outermost so all logs/responses
    # carry the correlation ID.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time"],
    )
    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(RequestIDMiddleware)
