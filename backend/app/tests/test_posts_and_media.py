"""Tests for posts, project showcases, media uploads, and cleanup lifecycle."""

from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch
import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from PIL import Image
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.core.exceptions import ConflictError, ServiceUnavailableError
from app.factory import create_app
from app.infrastructure.database import get_db_session
from app.infrastructure.email import DevEmailSender, get_email_sender
from app.infrastructure.redis import get_redis_client
from app.infrastructure.storage import LocalStorageProvider, get_storage_provider
from app.models import Base
from app.repositories.post_repository import PostRepository
from app.tests.auth_fakes import FakeAuthRedis


def _make_image_bytes(fmt: str, size: tuple[int, int] = (64, 64)) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", size, color=(40, 120, 200))
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture()
async def posts_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, LocalStorageProvider, DevEmailSender, Path]
]:
    """Create an isolated app with SQLite AsyncSession, FakeAuthRedis, and LocalStorageProvider."""
    storage_dir = tmp_path / "media_storage"
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        CORS_ORIGINS=["http://localhost:3000"],
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        STORAGE_PROVIDER="local",
        LOCAL_STORAGE_PATH=str(storage_dir),
        LOCAL_STORAGE_BASE_URL="http://testserver/media",
        MEDIA_MAX_FILE_SIZE_BYTES=50_000,
        MEDIA_MAX_IMAGE_WIDTH=512,
        MEDIA_MAX_IMAGE_HEIGHT=512,
        RATE_LIMIT_REGISTER_LIMIT=50,
        RATE_LIMIT_LOGIN_LIMIT=50,
        RATE_LIMIT_VERIFY_EMAIL_LIMIT=50,
        RATE_LIMIT_MEDIA_UPLOAD_LIMIT=50,
    )
    db_file = tmp_path / "posts_test.db"
    engine: AsyncEngine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    fake_redis = FakeAuthRedis()
    email_sender = DevEmailSender()
    storage = LocalStorageProvider(
        base_dir=storage_dir,
        base_url="http://testserver/media",
    )

    app = create_app(settings=settings)
    app.state.db_engine = engine
    app.state.db_session_factory = session_factory
    app.state.redis_client = fake_redis
    app.state.email_sender = email_sender
    app.state.storage_provider = storage

    async def _override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_redis_client] = lambda: fake_redis
    app.dependency_overrides[get_email_sender] = lambda: email_sender
    app.dependency_overrides[get_storage_provider] = lambda: storage

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield app, client, storage, email_sender, storage_dir

    await engine.dispose()


async def _create_user_token(
    client: AsyncClient,
    email_sender: DevEmailSender,
    *,
    email: str,
    username: str,
) -> str:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "StrongPass1!"},
    )
    assert reg.status_code == 201
    token = email_sender.outbox[-1].token
    assert token is not None
    await client.post("/api/v1/auth/verify-email", json={"token": token})
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass1!"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


async def test_post_crud_pagination_and_authorization(posts_env) -> None:
    """Verify text post creation, retrieval, cursor pagination, update, soft delete, and authz."""
    _, client, _, email_sender, _ = posts_env

    # Unauthenticated creation rejected
    unauth = await client.post(
        "/api/v1/posts/",
        json={"post_type": "TEXT", "content": "Hello"},
    )
    assert unauth.status_code == 401

    token_a = await _create_user_token(
        client, email_sender, email="author_a@example.com", username="author_a"
    )
    token_b = await _create_user_token(
        client, email_sender, email="author_b@example.com", username="author_b"
    )
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Invalid empty TEXT post
    invalid = await client.post(
        "/api/v1/posts/",
        headers=headers_a,
        json={"post_type": "TEXT", "content": "   "},
    )
    assert invalid.status_code == 422

    # Create 3 text posts
    created_ids: list[str] = []
    for idx in range(3):
        resp = await client.post(
            "/api/v1/posts/",
            headers=headers_a,
            json={"post_type": "TEXT", "content": f"Post #{idx}"},
        )
        assert resp.status_code == 201
        created_ids.append(resp.json()["id"])

    # Retrieve single post
    fetched = await client.get(f"/api/v1/posts/{created_ids[0]}")
    assert fetched.status_code == 200
    assert fetched.json()["author"]["username"] == "author_a"
    assert fetched.json()["content"] == "Post #0"

    # Cursor-based pagination on user posts (limit=2)
    page1 = await client.get("/api/v1/users/author_a/posts?limit=2")
    assert page1.status_code == 200
    p1_data = page1.json()
    assert len(p1_data["items"]) == 2
    assert p1_data["has_more"] is True
    assert p1_data["next_cursor"] is not None

    page2 = await client.get(
        f"/api/v1/users/author_a/posts?limit=2&cursor={p1_data['next_cursor']}"
    )
    assert page2.status_code == 200
    p2_data = page2.json()
    assert len(p2_data["items"]) == 1
    assert p2_data["has_more"] is False

    # Unauthorized update/delete by user B -> 403
    forbid_upd = await client.put(
        f"/api/v1/posts/{created_ids[0]}",
        headers=headers_b,
        json={"content": "Hacked"},
    )
    assert forbid_upd.status_code == 403

    forbid_del = await client.delete(
        f"/api/v1/posts/{created_ids[0]}",
        headers=headers_b,
    )
    assert forbid_del.status_code == 403

    # Owner update
    upd = await client.put(
        f"/api/v1/posts/{created_ids[0]}",
        headers=headers_a,
        json={"content": "Updated Post #0"},
    )
    assert upd.status_code == 200
    assert upd.json()["content"] == "Updated Post #0"

    # Soft delete
    deleted = await client.delete(f"/api/v1/posts/{created_ids[0]}", headers=headers_a)
    assert deleted.status_code == 200

    # Deleted post no longer retrievable
    after_del = await client.get(f"/api/v1/posts/{created_ids[0]}")
    assert after_del.status_code == 404


async def test_media_upload_formats_validation_and_cleanup(posts_env) -> None:
    """Verify JPEG/PNG/WebP uploads, rejections, storage failure, and DB rollback cleanup."""
    _, client, storage, email_sender, storage_dir = posts_env
    token = await _create_user_token(
        client, email_sender, email="media_dev@example.com", username="media_dev"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Create MEDIA post
    post_resp = await client.post(
        "/api/v1/posts/",
        headers=headers,
        json={"post_type": "MEDIA", "content": "Architecture diagrams"},
    )
    assert post_resp.status_code == 201
    post_id = post_resp.json()["id"]

    # Valid JPEG, PNG, WebP uploads (even with untrusted client filename/MIME)
    for fmt, ext in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
        img_bytes = _make_image_bytes(fmt, (80, 60))
        up = await client.post(
            f"/api/v1/posts/{post_id}/media",
            headers=headers,
            files={"file": (f"../../evil.{ext}", img_bytes, "text/plain")},
            data={"alt_text": f"{fmt} diagram"},
        )
        assert up.status_code == 201
        body = up.json()
        assert body["width"] == 80
        assert body["height"] == 60
        assert body["mime_type"] in {"image/jpeg", "image/png", "image/webp"}

    # Invalid SVG / signature rejected
    svg_resp = await client.post(
        f"/api/v1/posts/{post_id}/media",
        headers=headers,
        files={"file": ("bad.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")},
    )
    assert svg_resp.status_code == 400

    fake_jpg = await client.post(
        f"/api/v1/posts/{post_id}/media",
        headers=headers,
        files={"file": ("fake.jpg", b"not-a-real-image", "image/jpeg")},
    )
    assert fake_jpg.status_code == 400

    # Oversized file (> 50_000 bytes)
    oversized = await client.post(
        f"/api/v1/posts/{post_id}/media",
        headers=headers,
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * 51_000, "image/png")},
    )
    assert oversized.status_code == 400

    # Invalid dimensions (> 512x512)
    huge_dim_bytes = _make_image_bytes("PNG", (600, 600))
    bad_dim = await client.post(
        f"/api/v1/posts/{post_id}/media",
        headers=headers,
        files={"file": ("huge.png", huge_dim_bytes, "image/png")},
    )
    assert bad_dim.status_code == 400

    # Storage failure during upload -> 503
    with patch.object(
        storage,
        "upload",
        new=AsyncMock(side_effect=ServiceUnavailableError("disk full")),
    ):
        storage_fail = await client.post(
            f"/api/v1/posts/{post_id}/media",
            headers=headers,
            files={"file": ("ok.png", _make_image_bytes("PNG"), "image/png")},
        )
        assert storage_fail.status_code == 503

    # DB failure after upload -> compensating delete leaves no orphaned file
    before_files = list(storage_dir.rglob("*"))
    with patch.object(
        PostRepository,
        "add_media",
        new=AsyncMock(side_effect=ConflictError("duplicate media")),
    ):
        db_fail = await client.post(
            f"/api/v1/posts/{post_id}/media",
            headers=headers,
            files={"file": ("ok.png", _make_image_bytes("PNG"), "image/png")},
        )
        assert db_fail.status_code == 409
    after_files = list(storage_dir.rglob("*"))
    assert [p for p in after_files if p.is_file()] == [p for p in before_files if p.is_file()]

    # Soft-delete post cleans up all stored media files
    del_post = await client.delete(f"/api/v1/posts/{post_id}", headers=headers)
    assert del_post.status_code == 200
    remaining_files = [p for p in storage_dir.rglob("*") if p.is_file()]
    assert remaining_files == []


async def test_project_showcase_posts_and_authorization(posts_env) -> None:
    """Verify project showcase creation, validation, technology skills, and authz."""
    _, client, _, email_sender, _ = posts_env
    token_a = await _create_user_token(
        client, email_sender, email="proj_a@example.com", username="proj_a"
    )
    token_b = await _create_user_token(
        client, email_sender, email="proj_b@example.com", username="proj_b"
    )
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Missing title -> 422
    bad_title = await client.post(
        "/api/v1/posts/projects",
        headers=headers_a,
        json={
            "project_details": {
                "title": "   ",
                "description": "A cool project",
                "technologies": ["Python"],
            }
        },
    )
    assert bad_title.status_code == 422

    # Invalid URL -> 422
    bad_url = await client.post(
        "/api/v1/posts/projects",
        headers=headers_a,
        json={
            "project_details": {
                "title": "My Project",
                "description": "A cool project",
                "github_url": "javascript:alert(1)",
                "technologies": ["Python"],
            }
        },
    )
    assert bad_url.status_code == 422

    # Valid project creation
    created = await client.post(
        "/api/v1/posts/projects",
        headers=headers_a,
        json={
            "content": "Launched v1.0!",
            "project_details": {
                "title": "DevSocial Engine",
                "description": "Async modular monolith social platform.",
                "github_url": "https://github.com/example/devsocial",
                "live_demo_url": "https://devsocial.example.com",
                "technologies": ["Python", "FastAPI", "PostgreSQL", "python"],
            },
        },
    )
    assert created.status_code == 201
    proj = created.json()
    assert proj["post_type"] == "PROJECT"
    assert proj["project_details"]["title"] == "DevSocial Engine"
    tech_names = [t["normalized_name"] for t in proj["project_details"]["technologies"]]
    assert tech_names == ["python", "fastapi", "postgresql"]

    # Unauthorized update by user B -> 403
    forbid = await client.put(
        f"/api/v1/posts/{proj['id']}",
        headers=headers_b,
        json={
            "project_details": {
                "title": "Hijacked",
                "description": "Hijacked",
                "technologies": ["Rust"],
            }
        },
    )
    assert forbid.status_code == 403
