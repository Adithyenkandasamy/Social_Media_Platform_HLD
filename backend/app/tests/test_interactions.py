"""Tests for post likes, comments, replies, privacy, blocking, and constraints."""

from collections.abc import AsyncIterator
from pathlib import Path
import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.factory import create_app
from app.infrastructure.database import get_db_session
from app.infrastructure.email import DevEmailSender, get_email_sender
from app.infrastructure.redis import get_redis_client
from app.models import Base, PostLike, User
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def interactions_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession for likes/comments tests."""
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        CORS_ORIGINS=["http://localhost:3000"],
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        RATE_LIMIT_REGISTER_LIMIT=100,
        RATE_LIMIT_LOGIN_LIMIT=100,
        RATE_LIMIT_VERIFY_EMAIL_LIMIT=100,
    )
    db_file = tmp_path / "interactions_test.db"
    engine: AsyncEngine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    fake_redis = FakeAuthRedis()
    email_sender = DevEmailSender()

    app = create_app(settings=settings)
    app.state.db_engine = engine
    app.state.db_session_factory = session_factory
    app.state.redis_client = fake_redis
    app.state.email_sender = email_sender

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

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield app, client, email_sender, session_factory

    await engine.dispose()


async def _create_user(
    client: AsyncClient,
    email_sender: DevEmailSender,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    email: str,
    username: str,
    is_private: bool = False,
) -> tuple[uuid.UUID, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "StrongPass1!"},
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["user"]["id"])

    token = email_sender.outbox[-1].token
    assert token is not None
    await client.post("/api/v1/auth/verify-email", json={"token": token})

    if is_private:
        async with session_factory() as db:
            await db.execute(
                update(User).where(User.id == user_id).values(is_private=True)
            )
            await db.commit()

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass1!"},
    )
    assert login.status_code == 200
    return user_id, login.json()["access_token"]


async def _create_post(client: AsyncClient, token: str, content: str = "Hello") -> str:
    resp = await client.post(
        "/api/v1/posts/",
        headers={"Authorization": f"Bearer {token}"},
        json={"post_type": "TEXT", "content": content},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def test_likes_crud_counts_status_pagination_and_constraints(interactions_env) -> None:
    """Verify liking, unliking, duplicate prevention, post counts/is_liked, and DB constraint."""
    _, client, email_sender, sf = interactions_env
    uid_a, tok_a = await _create_user(client, email_sender, sf, email="la@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="lb@ex.com", username="bob")
    _, tok_c = await _create_user(client, email_sender, sf, email="lc@ex.com", username="carol")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}
    h_c = {"Authorization": f"Bearer {tok_c}"}

    post_id = await _create_post(client, tok_a, "Check out my post!")

    # Unauthenticated like -> 401
    assert (await client.post(f"/api/v1/posts/{post_id}/like")).status_code == 401

    # Bob and Carol like the post
    l_b = await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)
    assert l_b.status_code == 201
    assert l_b.json() == {"post_id": post_id, "liked": True, "like_count": 1}

    l_c = await client.post(f"/api/v1/posts/{post_id}/like", headers=h_c)
    assert l_c.status_code == 201
    assert l_c.json()["like_count"] == 2

    # Duplicate like -> 409
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)).status_code == 409

    # PostResponse includes like_count and viewer is_liked
    post_for_b = await client.get(f"/api/v1/posts/{post_id}", headers=h_b)
    assert post_for_b.json()["like_count"] == 2
    assert post_for_b.json()["is_liked"] is True

    post_for_a = await client.get(f"/api/v1/posts/{post_id}", headers=h_a)
    assert post_for_a.json()["like_count"] == 2
    assert post_for_a.json()["is_liked"] is False

    # Paginated likes list
    p1 = await client.get(f"/api/v1/posts/{post_id}/likes?limit=1")
    assert p1.status_code == 200
    assert len(p1.json()["items"]) == 1
    assert p1.json()["has_more"] is True
    p2 = await client.get(
        f"/api/v1/posts/{post_id}/likes?limit=1&cursor={p1.json()['next_cursor']}"
    )
    assert len(p2.json()["items"]) == 1
    assert p2.json()["has_more"] is False

    # Unlike & idempotent unlike
    u_b = await client.delete(f"/api/v1/posts/{post_id}/like", headers=h_b)
    assert u_b.status_code == 200
    assert u_b.json() == {"post_id": post_id, "liked": False, "like_count": 1}
    u_b2 = await client.delete(f"/api/v1/posts/{post_id}/like", headers=h_b)
    assert u_b2.status_code == 200

    # DB unique constraint check
    async with sf() as db:
        db.add(PostLike(user_id=uid_a, post_id=uuid.UUID(post_id)))
        await db.commit()
        db.add(PostLike(user_id=uid_a, post_id=uuid.UUID(post_id)))
        with pytest.raises(IntegrityError):
            await db.commit()
        await db.rollback()

    # Soft-deleted post -> 404
    await client.delete(f"/api/v1/posts/{post_id}", headers=h_a)
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)).status_code == 404


async def test_comments_replies_editing_deletion_and_pagination(interactions_env) -> None:
    """Verify comments, single-level replies, edit/delete authz, deleted parents, and pagination."""
    _, client, email_sender, sf = interactions_env
    _, tok_a = await _create_user(client, email_sender, sf, email="ca@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="cb@ex.com", username="bob")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    post_id = await _create_post(client, tok_a, "Discuss!")

    # Invalid comment length
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=h_a,
            json={"content": "   "},
        )
    ).status_code == 422

    # Create 2 top-level comments
    c1 = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_a,
        json={"content": "First comment"},
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]

    c2 = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_b,
        json={"content": "Second comment"},
    )
    assert c2.status_code == 201
    c2_id = c2.json()["id"]

    # Create a reply to c1
    r1 = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_b,
        json={"content": "Reply to first", "parent_id": c1_id},
    )
    assert r1.status_code == 201
    r1_id = r1.json()["id"]

    # Prevent reply to reply
    r_nested = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_a,
        json={"content": "Nested reply", "parent_id": r1_id},
    )
    assert r_nested.status_code == 400

    # Unauthorized edit/delete by Alice on Bob's comment
    assert (
        await client.put(
            f"/api/v1/comments/{c2_id}",
            headers=h_a,
            json={"content": "Hijacked"},
        )
    ).status_code == 403
    assert (await client.delete(f"/api/v1/comments/{c2_id}", headers=h_a)).status_code == 403

    # Owner edit updates content
    edited = await client.put(
        f"/api/v1/comments/{c2_id}",
        headers=h_b,
        json={"content": "Second comment (edited)"},
    )
    assert edited.status_code == 200
    assert edited.json()["content"] == "Second comment (edited)"

    # Delete c1 (has active reply r1 -> preserved as [deleted] placeholder)
    assert (await client.delete(f"/api/v1/comments/{c1_id}", headers=h_a)).status_code == 200

    # Cursor pagination on comments (limit=1)
    page1 = await client.get(f"/api/v1/posts/{post_id}/comments?limit=1")
    assert page1.status_code == 200
    assert len(page1.json()["items"]) == 1
    assert page1.json()["has_more"] is True

    page2 = await client.get(
        f"/api/v1/posts/{post_id}/comments?limit=1&cursor={page1.json()['next_cursor']}"
    )
    assert page2.status_code == 200
    p2_item = page2.json()["items"][0]
    assert p2_item["id"] == c1_id
    assert p2_item["is_deleted"] is True
    assert p2_item["content"] == "[deleted]"
    assert p2_item["author"] is None
    assert len(p2_item["replies"]) == 1
    assert p2_item["replies"][0]["content"] == "Reply to first"


async def test_privacy_and_blocking_across_likes_and_comments(interactions_env) -> None:
    """Verify private account and block restrictions apply consistently."""
    _, client, email_sender, sf = interactions_env
    _, tok_priv = await _create_user(
        client, email_sender, sf, email="priv@ex.com", username="priv_dev", is_private=True
    )
    _, tok_other = await _create_user(
        client, email_sender, sf, email="other@ex.com", username="other_dev"
    )
    h_priv = {"Authorization": f"Bearer {tok_priv}"}
    h_other = {"Authorization": f"Bearer {tok_other}"}

    post_id = await _create_post(client, tok_priv, "Private thoughts")

    # Non-follower cannot view, like, or comment on private user's post
    assert (await client.get(f"/api/v1/posts/{post_id}", headers=h_other)).status_code == 403
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_other)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=h_other,
            json={"content": "Hi"},
        )
    ).status_code == 403

    # Follow & accept -> now allowed
    req = await client.post("/api/v1/users/priv_dev/follow", headers=h_other)
    req_id = req.json()["id"]
    await client.post(f"/api/v1/follow-requests/{req_id}/accept", headers=h_priv)

    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_other)).status_code == 201
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=h_other,
            json={"content": "Nice post!"},
        )
    ).status_code == 201

    # Block -> immediately forbids further access, likes, and comments
    await client.post("/api/v1/users/other_dev/block", headers=h_priv)
    assert (await client.get(f"/api/v1/posts/{post_id}", headers=h_other)).status_code == 403
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_other)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=h_other,
            json={"content": "Blocked"},
        )
    ).status_code == 403
