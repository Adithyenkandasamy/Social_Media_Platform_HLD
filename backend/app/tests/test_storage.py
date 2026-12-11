"""Tests for LocalStorageProvider and path traversal prevention."""

from pathlib import Path

import pytest

from app.core.exceptions import BadRequestError
from app.infrastructure.storage import LocalStorageProvider


async def test_local_storage_upload_url_exists_and_delete(tmp_path: Path) -> None:
    """Verify upload, exists, URL generation, delete, and missing file behavior."""
    provider = LocalStorageProvider(
        base_dir=tmp_path,
        base_url="http://localhost:8000/media",
    )
    key = "posts/123/image.jpg"

    assert await provider.exists(key=key) is False
    assert await provider.delete(key=key) is False

    stored_key = await provider.upload(key=key, data=b"hello-bytes", content_type="image/jpeg")
    assert stored_key == key
    assert await provider.exists(key=key) is True
    assert await provider.generate_url(key=key) == "http://localhost:8000/media/posts/123/image.jpg"

    assert await provider.delete(key=key) is True
    assert await provider.exists(key=key) is False


@pytest.mark.parametrize(
    "malicious_key",
    [
        "../secret.txt",
        "posts/../../etc/passwd",
        "/etc/passwd",
        "posts\\windows\\path.jpg",
        "posts/bad\x00key.jpg",
        "..",
    ],
)
async def test_local_storage_prevents_path_traversal(
    tmp_path: Path,
    malicious_key: str,
) -> None:
    """Verify path traversal and malformed storage keys are rejected."""
    provider = LocalStorageProvider(
        base_dir=tmp_path,
        base_url="http://localhost:8000/media",
    )
    with pytest.raises(BadRequestError):
        await provider.upload(key=malicious_key, data=b"x", content_type="image/jpeg")
    with pytest.raises(BadRequestError):
        await provider.exists(key=malicious_key)
    with pytest.raises(BadRequestError):
        await provider.delete(key=malicious_key)
    with pytest.raises(BadRequestError):
        await provider.generate_url(key=malicious_key)
