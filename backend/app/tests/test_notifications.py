"""Tests for in-app notifications, event integration, cache invalidation, and security."""

from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock, patch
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
from app.models import Base, User
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def notif_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, FakeAuthRedis, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession and FakeAuthRedis."""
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
    db_file = tmp_path / "notif_test.db"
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
        yield app, client, fake_redis, email_sender, session_factory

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


async def test_follow_like_comment_reply_and_mention_notifications(notif_env) -> None:
    """Verify all notification event types, self-action exclusion, and deduplication."""
    _, client, _, email_sender, sf = notif_env
    _, tok_a = await _create_user(client, email_sender, sf, email="na@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="nb@ex.com", username="bob")
    _, tok_c = await _create_user(
        client, email_sender, sf, email="nc@ex.com", username="carol_priv", is_private=True
    )
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}
    h_c = {"Authorization": f"Bearer {tok_c}"}

    # 1. Public follow -> FOLLOW notification for Bob
    assert (await client.post("/api/v1/users/bob/follow", headers=h_a)).status_code == 201

    # 2. Private follow request -> FOLLOW_REQUEST for Carol, then accept -> FOLLOW_ACCEPTED for Alice
    req = await client.post("/api/v1/users/carol_priv/follow", headers=h_a)
    req_id = req.json()["id"]
    c_notifs = (await client.get("/api/v1/notifications", headers=h_c)).json()["items"]
    assert [n["notification_type"] for n in c_notifs] == ["FOLLOW_REQUEST"]

    assert (
        await client.post(f"/api/v1/follow-requests/{req_id}/accept", headers=h_c)
    ).status_code == 200
    a_notifs = (await client.get("/api/v1/notifications", headers=h_a)).json()["items"]
    assert [n["notification_type"] for n in a_notifs] == ["FOLLOW_ACCEPTED"]

    # 3. Alice posts with @bob and @alice (self-mention skipped!) and @nonexistent (skipped!)
    post = await client.post(
        "/api/v1/posts/",
        headers=h_a,
        json={"post_type": "TEXT", "content": "Shoutout @bob @alice @nobody_here!"},
    )
    post_id = post.json()["id"]

    # 4. Alice likes/comments on her own post -> no self-notifications
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_a)).status_code == 201
    c_self = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_a,
        json={"content": "Self comment"},
    )
    c_self_id = c_self.json()["id"]

    # 5. Bob likes & comments on Alice's post, and replies to Alice's comment
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)).status_code == 201
    await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_b,
        json={"content": "Nice post!"},
    )
    await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h_b,
        json={"content": "Reply here", "parent_id": c_self_id},
    )

    # Check Bob's notifications: MENTION, FOLLOW
    bob_notifs = (await client.get("/api/v1/notifications", headers=h_b)).json()["items"]
    assert {n["notification_type"] for n in bob_notifs} == {"MENTION", "FOLLOW"}

    # Check Alice's notifications: COMMENT_REPLY, POST_COMMENT, POST_LIKE, FOLLOW_ACCEPTED
    alice_notifs = (await client.get("/api/v1/notifications", headers=h_a)).json()["items"]
    assert {n["notification_type"] for n in alice_notifs} == {
        "COMMENT_REPLY",
        "POST_COMMENT",
        "POST_LIKE",
        "FOLLOW_ACCEPTED",
    }


async def test_notification_api_filters_pagination_read_delete_and_security(notif_env) -> None:
    """Verify filtering, pagination, unread cache invalidation, ownership, and blocking."""
    _, client, fake_redis, email_sender, sf = notif_env
    uid_a, tok_a = await _create_user(client, email_sender, sf, email="fa@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="fb@ex.com", username="bob")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # Unauthenticated rejected
    assert (await client.get("/api/v1/notifications")).status_code == 401
    assert (await client.get("/api/v1/notifications/unread-count")).status_code == 401

    # Generate 2 notifications for Alice (FOLLOW + POST_LIKE)
    await client.post("/api/v1/users/alice/follow", headers=h_b)
    post_id = (
        await client.post(
            "/api/v1/posts/",
            headers=h_a,
            json={"post_type": "TEXT", "content": "Hello"},
        )
    ).json()["id"]
    await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)

    # Unread count == 2 and cached in Redis
    uc = await client.get("/api/v1/notifications/unread-count", headers=h_a)
    assert uc.status_code == 200
    assert uc.json()["unread_count"] == 2
    assert await fake_redis.get(f"cache:notif:unread:{uid_a}") == "2"

    # Filter by type
    only_likes = await client.get(
        "/api/v1/notifications?notification_type=POST_LIKE", headers=h_a
    )
    assert len(only_likes.json()["items"]) == 1
    like_notif_id = only_likes.json()["items"][0]["notification_id"]

    # Cursor pagination (limit=1)
    p1 = await client.get("/api/v1/notifications?limit=1", headers=h_a)
    assert len(p1.json()["items"]) == 1
    assert p1.json()["has_more"] is True
    p2 = await client.get(
        f"/api/v1/notifications?limit=1&cursor={p1.json()['next_cursor']}",
        headers=h_a,
    )
    assert len(p2.json()["items"]) == 1
    assert p2.json()["has_more"] is False

    # Bob cannot read-mark or delete Alice's notification -> 403
    assert (
        await client.patch(f"/api/v1/notifications/{like_notif_id}/read", headers=h_b)
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/notifications/{like_notif_id}", headers=h_b)
    ).status_code == 403

    # Alice marks one as read -> unread_count becomes 1 & cache invalidated
    mr = await client.patch(f"/api/v1/notifications/{like_notif_id}/read", headers=h_a)
    assert mr.status_code == 200
    assert mr.json()["is_read"] is True
    assert await fake_redis.get(f"cache:notif:unread:{uid_a}") is None
    uc2 = await client.get("/api/v1/notifications/unread-count", headers=h_a)
    assert uc2.json()["unread_count"] == 1

    # Filter by is_read=false
    unread_list = await client.get("/api/v1/notifications?is_read=false", headers=h_a)
    assert len(unread_list.json()["items"]) == 1

    # Mark all as read -> unread_count == 0
    assert (await client.patch("/api/v1/notifications/read-all", headers=h_a)).status_code == 200
    uc3 = await client.get("/api/v1/notifications/unread-count", headers=h_a)
    assert uc3.json()["unread_count"] == 0

    # Delete one & clear all
    assert (
        await client.delete(f"/api/v1/notifications/{like_notif_id}", headers=h_a)
    ).status_code == 200
    assert (await client.delete("/api/v1/notifications", headers=h_a)).status_code == 200
    assert (await client.get("/api/v1/notifications", headers=h_a)).json()["items"] == []


async def test_failed_transaction_creates_no_notification_and_blocking_hides(notif_env) -> None:
    """Verify rolled-back operations create no notifications and blocks hide notifications."""
    _, client, _, email_sender, sf = notif_env
    _, tok_a = await _create_user(client, email_sender, sf, email="ta@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="tb@ex.com", username="bob")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    post_id = (
        await client.post(
            "/api/v1/posts/",
            headers=h_a,
            json={"post_type": "TEXT", "content": "Test tx"},
        )
    ).json()["id"]

    # Simulate DB commit failure after flush -> notification must be rolled back too
    with patch.object(
        AsyncSession,
        "commit",
        new=AsyncMock(side_effect=IntegrityError("stmt", "params", Exception("fail"))),
    ):
        resp = await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)
        assert resp.status_code == 500

    assert (await client.get("/api/v1/notifications", headers=h_a)).json()["items"] == []

    # Valid like creates notification, then blocking Bob hides notifications from Bob
    assert (await client.post(f"/api/v1/posts/{post_id}/like", headers=h_b)).status_code == 201
    assert len((await client.get("/api/v1/notifications", headers=h_a)).json()["items"]) == 1

    await client.post("/api/v1/users/bob/block", headers=h_a)
    assert (await client.get("/api/v1/notifications", headers=h_a)).json()["items"] == []
