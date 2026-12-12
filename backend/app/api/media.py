"""Local development media serving endpoint (never executes uploaded files)."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.infrastructure.storage import LocalStorageProvider

router = APIRouter(tags=["media"])

_ALLOWED_MIME_BY_EXT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.get("/media/{storage_key:path}", include_in_schema=False)
async def serve_local_media(storage_key: str, request: Request) -> FileResponse:
    """Serve validated image files from LocalStorageProvider with nosniff header."""
    settings: Settings = request.app.state.settings
    if settings.STORAGE_PROVIDER != "local":
        raise NotFoundError("Media file not found.")

    provider = LocalStorageProvider(
        base_dir=Path(settings.LOCAL_STORAGE_PATH),
        base_url=settings.LOCAL_STORAGE_BASE_URL,
    )
    target = provider._resolve_safe_path(storage_key)  # noqa: SLF001
    mime_type = _ALLOWED_MIME_BY_EXT.get(target.suffix.lower())
    if mime_type is None or not target.is_file():
        raise NotFoundError("Media file not found.")

    return FileResponse(
        path=target,
        media_type=mime_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )
