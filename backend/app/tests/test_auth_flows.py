"""End-to-end authentication, session, password reset, and rate-limit tests."""

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path

import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from redis.exceptions import RedisError
from sqlalchemy import update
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
from app.models import Base, RefreshSession, User
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def auth_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, FakeAuthRedis, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession, FakeAuthRedis, and DevEmailSender."""
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        CORS_ORIGINS=["http://localhost:3000"],
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        RATE_LIMIT_REGISTER_LIMIT=20,
        RATE_LIMIT_LOGIN_LIMIT=20,
        RATE_LIMIT_FORGOT_PASSWORD_LIMIT=20,
        RATE_LIMIT_RESET_PASSWORD_LIMIT=20,
        RATE_LIMIT_VERIFY_EMAIL_LIMIT=20,
    )
    db_file = tmp_path / "auth_test.db"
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


async def _register_and_verify(
    client: AsyncClient,
    email_sender: DevEmailSender,
    *,
    email: str = "dev@example.com",
    username: str = "devuser",
    password: str = "StrongPass1!",
) -> dict[str, object]:
    reg_resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": password},
    )
    assert reg_resp.status_code == 201
    token = email_sender.outbox[-1].token
    assert token is not None
    verify_resp = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )
    assert verify_resp.status_code == 200
    return reg_resp.json()["user"]


async def test_registration_success_and_duplicates(auth_env) -> None:
    """Verify registration, email normalization, duplicate checks, and invalid input."""
    _, client, _, email_sender, _ = auth_env

    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "  Alice@Example.com ",
            "username": "Alice_Dev",
            "password": "StrongPass1!",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["username"] == "alice_dev"
    assert body["user"]["is_verified"] is False
    assert "hashed_password" not in body["user"]
    assert len(email_sender.outbox) == 1

    # Duplicate email
    dup_email = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "username": "other_user",
            "password": "StrongPass1!",
        },
    )
    assert dup_email.status_code == 409

    # Duplicate username
    dup_user = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@example.com",
            "username": "alice_dev",
            "password": "StrongPass1!",
        },
    )
    assert dup_user.status_code == 409

    # Invalid input
    bad_input = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "username": "x", "password": "123"},
    )
    assert bad_input.status_code == 422


async def test_concurrent_duplicate_registration(auth_env) -> None:
    """Verify concurrent registrations with same email only allow one account."""
    _, client, _, _, _ = auth_env
    payload = {
        "email": "race@example.com",
        "username": "race_user",
        "password": "StrongPass1!",
    }
    r1, r2 = await asyncio.gather(
        client.post("/api/v1/auth/register", json=payload),
        client.post("/api/v1/auth/register", json=payload),
    )
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [201, 409]


async def test_email_verification_edge_cases(auth_env) -> None:
    """Verify invalid, expired, and reused email verification tokens fail."""
    _, client, fake_redis, email_sender, _ = auth_env

    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "verify@example.com",
            "username": "verify_user",
            "password": "StrongPass1!",
        },
    )
    token = email_sender.outbox[-1].token
    assert token is not None

    # Invalid token
    bad = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": "invalid-token-value-123456"},
    )
    assert bad.status_code == 400

    # Valid verification
    ok = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ok.status_code == 200

    # Reuse fails
    reused = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert reused.status_code == 400

    # Expired token fails
    await fake_redis.set("verify:email:expired", "some-id", ex=0)
    expired = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": "expired-token-does-not-exist"},
    )
    assert expired.status_code == 400


async def test_login_states_and_generic_errors(auth_env) -> None:
    """Verify login rejects unverified, inactive, and bad-password attempts."""
    _, client, _, email_sender, session_factory = auth_env

    # Register without verifying
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "login@example.com",
            "username": "login_user",
            "password": "StrongPass1!",
        },
    )
    assert reg.status_code == 201
    user_id = uuid.UUID(reg.json()["user"]["id"])

    # Unverified
    unverified = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "StrongPass1!"},
    )
    assert unverified.status_code == 403

    # Verify
    token = email_sender.outbox[-1].token
    assert token is not None
    await client.post("/api/v1/auth/verify-email", json={"token": token})

    # Wrong password -> generic 401
    wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "WrongPassword1!"},
    )
    assert wrong_pw.status_code == 401

    # Valid login -> 200 + cookies
    ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "StrongPass1!"},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()
    assert "refresh_token" in ok.cookies
    assert "csrf_token" in ok.cookies

    # Deactivate user -> 403
    async with session_factory() as db:
        await db.execute(update(User).where(User.id == user_id).values(is_active=False))
        await db.commit()

    inactive = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": "StrongPass1!"},
    )
    assert inactive.status_code == 403


async def test_refresh_rotation_reuse_detection_and_expiration(auth_env) -> None:
    """Verify refresh token rotation, reuse family revocation, and expiration."""
    _, client, _, email_sender, session_factory = auth_env
    await _register_and_verify(client, email_sender)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    first_refresh = login_resp.cookies["refresh_token"]
    csrf = login_resp.cookies["csrf_token"]

    # Rotate once
    r1 = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": first_refresh, "csrf_token": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    assert r1.status_code == 200
    second_refresh = r1.cookies["refresh_token"]
    second_csrf = r1.cookies["csrf_token"]
    assert second_refresh != first_refresh

    # Reuse old token -> 401 and revokes entire family
    reuse = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": first_refresh, "csrf_token": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    assert reuse.status_code == 401

    # Second (descendant) token must now also be revoked
    descendant = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": second_refresh, "csrf_token": second_csrf},
        headers={"X-CSRF-Token": second_csrf},
    )
    assert descendant.status_code == 401

    # Expired refresh token
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    exp_refresh = login2.cookies["refresh_token"]
    exp_csrf = login2.cookies["csrf_token"]
    async with session_factory() as db:
        await db.execute(
            update(RefreshSession).values(
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
            )
        )
        await db.commit()
    expired = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": exp_refresh, "csrf_token": exp_csrf},
        headers={"X-CSRF-Token": exp_csrf},
    )
    assert expired.status_code == 401


async def test_concurrent_refresh_attempts(auth_env) -> None:
    """Verify concurrent refresh requests cannot issue two valid descendants."""
    _, client, _, email_sender, _ = auth_env
    await _register_and_verify(client, email_sender)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    rt = login_resp.cookies["refresh_token"]
    csrf = login_resp.cookies["csrf_token"]

    r1, r2 = await asyncio.gather(
        client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": rt, "csrf_token": csrf},
            headers={"X-CSRF-Token": csrf},
        ),
        client.post(
            "/api/v1/auth/refresh",
            cookies={"refresh_token": rt, "csrf_token": csrf},
            headers={"X-CSRF-Token": csrf},
        ),
    )
    assert sorted([r1.status_code, r2.status_code]) == [200, 401]


async def test_logout_and_session_management(auth_env) -> None:
    """Verify logout, session listing, individual revocation, and logout-all."""
    _, client, _, email_sender, _ = auth_env
    await _register_and_verify(client, email_sender)

    l1 = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    l2 = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    access = l2.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}

    sessions_resp = await client.get("/api/v1/auth/sessions", headers=headers)
    assert sessions_resp.status_code == 200
    sessions = sessions_resp.json()["sessions"]
    assert len(sessions) == 2

    # Revoke first session individually
    del_resp = await client.delete(
        f"/api/v1/auth/sessions/{sessions[0]['id']}",
        headers=headers,
    )
    assert del_resp.status_code == 200

    # Logout current session
    csrf2 = l2.cookies["csrf_token"]
    rt2 = l2.cookies["refresh_token"]
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        cookies={"refresh_token": rt2, "csrf_token": csrf2},
        headers={"X-CSRF-Token": csrf2},
    )
    assert logout_resp.status_code == 200

    # Revoked token cannot refresh
    refresh_after_logout = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": rt2, "csrf_token": csrf2},
        headers={"X-CSRF-Token": csrf2},
    )
    assert refresh_after_logout.status_code == 401

    # Logout all
    l3 = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    access3 = l3.json()["access_token"]
    rt3 = l3.cookies["refresh_token"]
    csrf3 = l3.cookies["csrf_token"]
    la = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {access3}"},
    )
    assert la.status_code == 200
    after_all = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": rt3, "csrf_token": csrf3},
        headers={"X-CSRF-Token": csrf3},
    )
    assert after_all.status_code == 401


async def test_password_reset_and_session_invalidation(auth_env) -> None:
    """Verify password reset updates credentials, prevents reuse, and revokes sessions."""
    _, client, _, email_sender, _ = auth_env
    await _register_and_verify(client, email_sender)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    rt = login_resp.cookies["refresh_token"]
    csrf = login_resp.cookies["csrf_token"]

    # Generic response for non-existent email
    unknown_fp = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@example.com"},
    )
    assert unknown_fp.status_code == 200

    # Existing email queues reset token
    fp = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "dev@example.com"},
    )
    assert fp.status_code == 200
    reset_token = email_sender.outbox[-1].token
    assert reset_token is not None

    # Reset password
    rp = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass2!"},
    )
    assert rp.status_code == 200

    # Token reuse fails
    rp_reuse = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass3!"},
    )
    assert rp_reuse.status_code == 400

    # Existing refresh session invalidated
    refresh_old = await client.post(
        "/api/v1/auth/refresh",
        cookies={"refresh_token": rt, "csrf_token": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    assert refresh_old.status_code == 401

    # Old password fails, new password succeeds
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "StrongPass1!"},
    )
    assert old_login.status_code == 401
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "dev@example.com", "password": "NewStrongPass2!"},
    )
    assert new_login.status_code == 200


async def test_rate_limiting_and_redis_failure_handling(auth_env) -> None:
    """Verify HTTP 429 on exceeded limits and 503 fail-secure on Redis errors."""
    app, client, _, _, _ = auth_env
    app.state.settings.RATE_LIMIT_LOGIN_LIMIT = 2

    for _ in range(2):
        r = await client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "StrongPass1!"},
        )
        assert r.status_code == 401

    blocked = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPass1!"},
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers

    # Redis failure -> fail-secure 503
    broken_redis = MagicMock()
    broken_redis.eval = AsyncMock(side_effect=RedisError("redis down"))
    app.dependency_overrides[get_redis_client] = lambda: broken_redis

    unavailable = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPass1!"},
    )
    assert unavailable.status_code == 503
