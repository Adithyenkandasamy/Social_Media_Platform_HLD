"""Tests for follow system, account privacy, follow requests, blocking, and constraints."""

import asyncio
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
from app.models import Base, Block, Follow, FollowStatus, User
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def social_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession for social graph tests."""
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
    db_file = tmp_path / "social_test.db"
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


async def test_follow_public_unfollow_self_and_duplicates(social_env) -> None:
    """Verify public follow, unfollow, graceful nonexistent unfollow, self-follow, duplicates."""
    _, client, email_sender, sf = social_env
    _, tok_a = await _create_user(client, email_sender, sf, email="a@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="b@ex.com", username="bob")
    h_a = {"Authorization": f"Bearer {tok_a}"}

    # Self-follow rejected
    self_f = await client.post("/api/v1/users/alice/follow", headers=h_a)
    assert self_f.status_code == 400

    # Follow public user -> ACCEPTED
    f1 = await client.post("/api/v1/users/bob/follow", headers=h_a)
    assert f1.status_code == 201
    assert f1.json()["status"] == "ACCEPTED"
    assert f1.json()["accepted_at"] is not None

    # Duplicate follow rejected
    dup = await client.post("/api/v1/users/bob/follow", headers=h_a)
    assert dup.status_code == 409

    # Unfollow succeeds
    unf = await client.delete("/api/v1/users/bob/follow", headers=h_a)
    assert unf.status_code == 200

    # Graceful unfollow when nonexistent
    unf2 = await client.delete("/api/v1/users/bob/follow", headers=h_a)
    assert unf2.status_code == 200


async def test_private_account_follow_requests_and_privacy(social_env) -> None:
    """Verify pending requests, accept/reject, authorization, and private list visibility."""
    _, client, email_sender, sf = social_env
    _, tok_a = await _create_user(client, email_sender, sf, email="pa@ex.com", username="alice")
    _, tok_b = await _create_user(
        client, email_sender, sf, email="pb@ex.com", username="bob_priv", is_private=True
    )
    _, tok_c = await _create_user(client, email_sender, sf, email="pc@ex.com", username="carol")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}
    h_c = {"Authorization": f"Bearer {tok_c}"}

    # Alice requests to follow private Bob -> PENDING
    req_a = await client.post("/api/v1/users/bob_priv/follow", headers=h_a)
    assert req_a.status_code == 201
    assert req_a.json()["status"] == "PENDING"
    req_a_id = req_a.json()["id"]

    # Carol also requests
    req_c = await client.post("/api/v1/users/bob_priv/follow", headers=h_c)
    assert req_c.status_code == 201
    req_c_id = req_c.json()["id"]

    # Private followers list hidden from unauthenticated & non-follower Alice
    assert (await client.get("/api/v1/users/bob_priv/followers")).status_code == 403
    assert (await client.get("/api/v1/users/bob_priv/followers", headers=h_a)).status_code == 403

    # Bob lists incoming requests
    reqs = await client.get("/api/v1/follow-requests", headers=h_b)
    assert reqs.status_code == 200
    assert len(reqs.json()["items"]) == 2

    # Unauthorized accept/reject by Carol -> 403
    assert (
        await client.post(f"/api/v1/follow-requests/{req_a_id}/accept", headers=h_c)
    ).status_code == 403
    assert (
        await client.post(f"/api/v1/follow-requests/{req_a_id}/reject", headers=h_c)
    ).status_code == 403

    # Bob accepts Alice, rejects Carol
    acc = await client.post(f"/api/v1/follow-requests/{req_a_id}/accept", headers=h_b)
    assert acc.status_code == 200
    assert acc.json()["status"] == "ACCEPTED"
    assert acc.json()["accepted_at"] is not None

    # Repeated accept -> 409
    assert (
        await client.post(f"/api/v1/follow-requests/{req_a_id}/accept", headers=h_b)
    ).status_code == 409

    rej = await client.post(f"/api/v1/follow-requests/{req_c_id}/reject", headers=h_b)
    assert rej.status_code == 200

    # Repeated reject -> 404 (removed)
    assert (
        await client.post(f"/api/v1/follow-requests/{req_c_id}/reject", headers=h_b)
    ).status_code == 404

    # Accepted follower Alice can now view Bob's followers & following (excluding pending)
    followers = await client.get("/api/v1/users/bob_priv/followers", headers=h_a)
    assert followers.status_code == 200
    assert [u["username"] for u in followers.json()["items"]] == ["alice"]


async def test_followers_following_pagination_and_status(social_env) -> None:
    """Verify cursor pagination on followers/following and follow-status flags."""
    _, client, email_sender, sf = social_env
    _, tok_target = await _create_user(client, email_sender, sf, email="t@ex.com", username="target")
    _, tok_1 = await _create_user(client, email_sender, sf, email="u1@ex.com", username="user1")
    _, tok_2 = await _create_user(client, email_sender, sf, email="u2@ex.com", username="user2")
    _, tok_3 = await _create_user(client, email_sender, sf, email="u3@ex.com", username="user3")

    for tok in (tok_1, tok_2, tok_3):
        r = await client.post(
            "/api/v1/users/target/follow",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r.status_code == 201

    p1 = await client.get("/api/v1/users/target/followers?limit=2")
    assert p1.status_code == 200
    assert len(p1.json()["items"]) == 2
    assert p1.json()["has_more"] is True

    p2 = await client.get(
        f"/api/v1/users/target/followers?limit=2&cursor={p1.json()['next_cursor']}"
    )
    assert p2.status_code == 200
    assert len(p2.json()["items"]) == 1
    assert p2.json()["has_more"] is False

    # Following list for user1
    fg = await client.get("/api/v1/users/user1/following")
    assert fg.status_code == 200
    assert [u["username"] for u in fg.json()["items"]] == ["target"]

    # Status check
    st = await client.get(
        "/api/v1/users/target/follow-status",
        headers={"Authorization": f"Bearer {tok_1}"},
    )
    assert st.status_code == 200
    assert st.json() == {
        "is_following": True,
        "is_followed_by": False,
        "is_following_request_pending": False,
        "is_followed_by_request_pending": False,
        "is_blocked": False,
        "has_blocked": False,
    }


async def test_blocking_removes_follows_and_prevents_new_follows(social_env) -> None:
    """Verify blocking removes bidirectional follows/requests and unblocking does not restore."""
    _, client, email_sender, sf = social_env
    _, tok_a = await _create_user(client, email_sender, sf, email="ba@ex.com", username="alice")
    _, tok_b = await _create_user(client, email_sender, sf, email="bb@ex.com", username="bob")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # Mutual follow
    assert (await client.post("/api/v1/users/bob/follow", headers=h_a)).status_code == 201
    assert (await client.post("/api/v1/users/alice/follow", headers=h_b)).status_code == 201

    # Self-block rejected
    assert (await client.post("/api/v1/users/alice/block", headers=h_a)).status_code == 400

    # Alice blocks Bob
    blk = await client.post("/api/v1/users/bob/block", headers=h_a)
    assert blk.status_code == 201

    # Blocked list shows Bob
    blks = await client.get("/api/v1/users/me/blocks", headers=h_a)
    assert blks.status_code == 200
    assert [u["username"] for u in blks.json()["items"]] == ["bob"]

    # Existing follows removed in both directions
    st_a = await client.get("/api/v1/users/bob/follow-status", headers=h_a)
    assert st_a.json()["is_following"] is False
    assert st_a.json()["is_followed_by"] is False
    assert st_a.json()["has_blocked"] is True

    st_b = await client.get("/api/v1/users/alice/follow-status", headers=h_b)
    assert st_b.json()["is_blocked"] is True

    # Follow attempts in either direction fail
    assert (await client.post("/api/v1/users/bob/follow", headers=h_a)).status_code == 403
    assert (await client.post("/api/v1/users/alice/follow", headers=h_b)).status_code == 403

    # Unblock does not restore previous follows
    unblk = await client.delete("/api/v1/users/bob/block", headers=h_a)
    assert unblk.status_code == 200

    st_after = await client.get("/api/v1/users/bob/follow-status", headers=h_a)
    assert st_after.json()["is_following"] is False
    assert st_after.json()["is_followed_by"] is False
    assert st_after.json()["has_blocked"] is False


async def test_database_constraints_and_concurrency(social_env) -> None:
    """Verify DB check/unique constraints and concurrent duplicate follow/accept/reject."""
    _, client, email_sender, sf = social_env
    uid_a, tok_a = await _create_user(client, email_sender, sf, email="ca@ex.com", username="alice")
    uid_b, tok_b = await _create_user(
        client, email_sender, sf, email="cb@ex.com", username="bob_priv", is_private=True
    )
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # DB self-follow constraint
    async with sf() as db:
        db.add(
            Follow(
                follower_id=uid_a,
                followed_id=uid_a,
                status=FollowStatus.ACCEPTED,
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()
        await db.rollback()

        # DB self-block constraint
        db.add(Block(blocker_id=uid_a, blocked_id=uid_a))
        with pytest.raises(IntegrityError):
            await db.commit()
        await db.rollback()

    # Concurrent duplicate follow requests -> one 201, one 409
    r1, r2 = await asyncio.gather(
        client.post("/api/v1/users/bob_priv/follow", headers=h_a),
        client.post("/api/v1/users/bob_priv/follow", headers=h_a),
    )
    assert sorted([r1.status_code, r2.status_code]) == [201, 409]
    req_id = r1.json()["id"] if r1.status_code == 201 else r2.json()["id"]

    # Concurrent accept vs reject -> only one succeeds (200), the other gets 409
    acc_resp, rej_resp = await asyncio.gather(
        client.post(f"/api/v1/follow-requests/{req_id}/accept", headers=h_b),
        client.post(f"/api/v1/follow-requests/{req_id}/reject", headers=h_b),
    )
    assert sorted([acc_resp.status_code, rej_resp.status_code]) == [200, 409]
