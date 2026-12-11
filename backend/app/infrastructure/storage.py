"""Object storage abstraction with LocalFilesystem and S3-compatible providers."""

import asyncio
import logging
from pathlib import Path
import posixpath
from typing import Any, Protocol

from fastapi import Request

from app.core.config import Settings
from app.core.exceptions import BadRequestError, ServiceUnavailableError

logger = logging.getLogger(__name__)


def _validate_storage_key(key: str) -> str:
    """Validate storage key to prevent path traversal and malformed paths."""
    if not key or "\x00" in key or "\\" in key or key.startswith("/"):
        raise BadRequestError("Invalid storage key.")
    normalized = posixpath.normpath(key)
    if normalized in (".", "..") or normalized.startswith("../") or "/../" in normalized:
        raise BadRequestError("Invalid storage key.")
    return normalized


class StorageProvider(Protocol):
    """Abstract interface for object storage operations."""

    async def upload(self, *, key: str, data: bytes, content_type: str) -> str:
        """Upload object bytes and return the stored key."""

    async def delete(self, *, key: str) -> bool:
        """Delete object by key; return True if deleted, False if missing."""

    async def exists(self, *, key: str) -> bool:
        """Return True if object exists at key."""

    async def generate_url(self, *, key: str) -> str:
        """Generate an access URL for the stored object."""


class LocalStorageProvider:
    """Development local filesystem storage provider with strict path confinement."""

    def __init__(self, *, base_dir: Path, base_url: str) -> None:
        self._base_dir = base_dir.resolve()
        self._base_url = base_url.rstrip("/")

    def _resolve_safe_path(self, key: str) -> Path:
        safe_key = _validate_storage_key(key)
        target = (self._base_dir / safe_key).resolve()
        try:
            target.relative_to(self._base_dir)
        except ValueError as exc:
            raise BadRequestError("Invalid storage key.") from exc
        return target

    async def upload(self, *, key: str, data: bytes, content_type: str) -> str:
        """Write bytes safely under base_dir."""
        del content_type
        target = self._resolve_safe_path(key)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        try:
            await asyncio.to_thread(_write)
        except OSError as exc:
            logger.error("Local storage upload failed: %s", type(exc).__name__)
            raise ServiceUnavailableError("Media storage upload failed.") from exc
        return key

    async def delete(self, *, key: str) -> bool:
        """Delete file if it exists."""
        target = self._resolve_safe_path(key)

        def _remove() -> bool:
            if not target.exists():
                return False
            target.unlink()
            return True

        try:
            return await asyncio.to_thread(_remove)
        except OSError as exc:
            logger.warning("Local storage delete failed: %s", type(exc).__name__)
            return False

    async def exists(self, *, key: str) -> bool:
        """Check whether file exists on disk."""
        target = self._resolve_safe_path(key)
        return await asyncio.to_thread(target.is_file)

    async def generate_url(self, *, key: str) -> str:
        """Return development URL for the stored key."""
        safe_key = _validate_storage_key(key)
        return f"{self._base_url}/{safe_key}"


class S3StorageProvider:
    """Production async S3-compatible object storage provider via aioboto3."""

    def __init__(
        self,
        *,
        bucket_name: str,
        region_name: str,
        endpoint_url: str | None = None,
        aws_access_key_id: str | None = None,
        aws_secret_access_key: str | None = None,
        presigned_url_expire_seconds: int = 3600,
    ) -> None:
        self._bucket = bucket_name
        self._region = region_name
        self._endpoint_url = endpoint_url or None
        self._access_key_id = aws_access_key_id
        self._secret_access_key = aws_secret_access_key
        self._presign_ttl = presigned_url_expire_seconds

    def _get_session(self) -> Any:
        try:
            import aioboto3
        except ImportError as exc:
            raise ServiceUnavailableError("S3 storage dependency (aioboto3) is not installed.") from exc
        return aioboto3.Session(
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
            region_name=self._region,
        )

    async def upload(self, *, key: str, data: bytes, content_type: str) -> str:
        """Upload object bytes to S3."""
        safe_key = _validate_storage_key(key)
        session = self._get_session()
        try:
            async with session.client("s3", endpoint_url=self._endpoint_url) as client:
                await client.put_object(
                    Bucket=self._bucket,
                    Key=safe_key,
                    Body=data,
                    ContentType=content_type,
                )
        except Exception as exc:
            logger.error("S3 upload failed: %s", type(exc).__name__)
            raise ServiceUnavailableError("Media storage upload failed.") from exc
        return safe_key

    async def delete(self, *, key: str) -> bool:
        """Delete object from S3."""
        safe_key = _validate_storage_key(key)
        session = self._get_session()
        try:
            async with session.client("s3", endpoint_url=self._endpoint_url) as client:
                await client.delete_object(Bucket=self._bucket, Key=safe_key)
            return True
        except Exception as exc:
            logger.warning("S3 delete failed: %s", type(exc).__name__)
            return False

    async def exists(self, *, key: str) -> bool:
        """Check object existence via S3 head_object."""
        safe_key = _validate_storage_key(key)
        session = self._get_session()
        try:
            async with session.client("s3", endpoint_url=self._endpoint_url) as client:
                await client.head_object(Bucket=self._bucket, Key=safe_key)
            return True
        except Exception:
            return False

    async def generate_url(self, *, key: str) -> str:
        """Generate a presigned GET URL for the stored object."""
        safe_key = _validate_storage_key(key)
        session = self._get_session()
        try:
            async with session.client("s3", endpoint_url=self._endpoint_url) as client:
                url = await client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self._bucket, "Key": safe_key},
                    ExpiresIn=self._presign_ttl,
                )
            return str(url)
        except Exception as exc:
            logger.error("S3 presigned URL generation failed: %s", type(exc).__name__)
            raise ServiceUnavailableError("Failed to generate media URL.") from exc


def get_storage_provider(request: Request) -> StorageProvider:
    """FastAPI dependency returning the configured StorageProvider."""
    cached: StorageProvider | None = getattr(request.app.state, "storage_provider", None)
    if cached is not None:
        return cached

    settings: Settings = request.app.state.settings
    provider: StorageProvider
    if settings.STORAGE_PROVIDER == "s3":
        provider = S3StorageProvider(
            bucket_name=settings.S3_BUCKET_NAME,
            region_name=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=(
                settings.S3_ACCESS_KEY_ID.get_secret_value()
                if settings.S3_ACCESS_KEY_ID
                else None
            ),
            aws_secret_access_key=(
                settings.S3_SECRET_ACCESS_KEY.get_secret_value()
                if settings.S3_SECRET_ACCESS_KEY
                else None
            ),
            presigned_url_expire_seconds=settings.S3_PRESIGNED_URL_EXPIRE_SECONDS,
        )
    else:
        provider = LocalStorageProvider(
            base_dir=Path(settings.LOCAL_STORAGE_PATH),
            base_url=settings.LOCAL_STORAGE_BASE_URL,
        )

    request.app.state.storage_provider = provider
    return provider
