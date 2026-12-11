"""Secure image upload validation using magic-byte signatures and Pillow."""

from dataclasses import dataclass
from io import BytesIO
import uuid

from PIL import Image, UnidentifiedImageError

from app.core.exceptions import BadRequestError

_FORMAT_METADATA: dict[str, tuple[str, str]] = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


@dataclass(frozen=True)
class ValidatedImage:
    """Result of strict binary image validation."""

    data: bytes
    mime_type: str
    extension: str
    file_size: int
    width: int
    height: int


def _has_supported_signature(data: bytes) -> bool:
    """Verify magic-byte signatures for JPEG, PNG, or WebP (rejecting SVG/etc.)."""
    if data.startswith(b"\xff\xd8\xff"):
        return True
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def validate_image_upload(
    data: bytes,
    *,
    max_size_bytes: int,
    max_width: int,
    max_height: int,
) -> ValidatedImage:
    """Validate uploaded image bytes without trusting client filename or MIME header."""
    file_size = len(data)
    if file_size == 0:
        raise BadRequestError("Uploaded file is empty.")
    if file_size > max_size_bytes:
        raise BadRequestError(
            f"Uploaded file exceeds maximum allowed size of {max_size_bytes} bytes."
        )

    if not _has_supported_signature(data):
        raise BadRequestError(
            "Unsupported or invalid image format. Only JPEG, PNG, and WebP are allowed."
        )

    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise BadRequestError("Uploaded file is not a valid image.") from exc

    if fmt not in _FORMAT_METADATA:
        raise BadRequestError(
            "Unsupported image format. Only JPEG, PNG, and WebP are allowed."
        )

    if width <= 0 or height <= 0 or width > max_width or height > max_height:
        raise BadRequestError(
            f"Image dimensions ({width}x{height}) exceed maximum allowed ({max_width}x{max_height})."
        )

    mime_type, extension = _FORMAT_METADATA[fmt]
    return ValidatedImage(
        data=data,
        mime_type=mime_type,
        extension=extension,
        file_size=file_size,
        width=width,
        height=height,
    )


def generate_media_storage_key(*, post_id: uuid.UUID, extension: str) -> str:
    """Generate a collision-free random storage key under the post's prefix."""
    return f"posts/{post_id}/{uuid.uuid4().hex}.{extension}"
