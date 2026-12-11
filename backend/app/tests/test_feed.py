"""Tests for Following, For You, Latest, and Project feeds."""

from collections.abc import AsyncIterator
from pathlib import Path
import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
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
from app.infrastructure.storage import LocalStorageProvider, get_storage_provider
from app.models import Base, User
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def feed_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession for feed tests."""
    storage_dir = tmp_path / "feed_storage"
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
        RATE_LIMIT_REGISTER_LIMIT=100,
        RATE_LIMIT_LOGIN_LIMIT=100,
        RATE_LIMIT_VERIFY_EMAIL_LIMIT=100,
    )
    db_file = tmp_path / "feed_test.db"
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


async def test_feed_empty_and_unauthorized(feed_env) -> None:
    """Verify unauthorized access returns 401 and empty feeds return empty list."""
    _, client, email_sender, sf = feed_env

    assert (await client.get("/api/v1/feed/following")).status_code == 401
    assert (await client.get("/api/v1/feed/for-you")).status_code == 401

    _, tok = await _create_user(client, email_sender, sf, email="e@ex.com", username="empty_dev")
    headers = {"Authorization": f"Bearer {tok}"}

    for path in (
        "/api/v1/feed/following",
        "/api/v1/feed/for-you",
        "/api/v1/feed/latest",
        "/api/v1/feed/projects",
    ):
        r = await client.get(path, headers=headers)
        assert r.status_code == 200
        assert r.json() == {"items": [], "next_cursor": None, "has_more": False}


async def test_following_and_latest_feeds_privacy_blocks_and_pagination(feed_env) -> None:
    """Verify following/latest feeds respect ACCEPTED follows, drafts, soft-delete, and blocks."""
    _, client, email_sender, sf = feed_env
    _, tok_me = await _create_user(client, email_sender, sf, email="me@ex.com", username="me_dev")
    _, tok_pub = await _create_user(client, email_sender, sf, email="pub@ex.com", username="pub_dev")
    _, tok_priv = await _create_user(
        client, email_sender, sf, email="priv@ex.com", username="priv_dev", is_private=True
    )
    _, tok_blk = await _create_user(client, email_sender, sf, email="blk@ex.com", username="blk_dev")

    h_me = {"Authorization": f"Bearer {tok_me}"}
    h_pub = {"Authorization": f"Bearer {tok_pub}"}
    h_priv = {"Authorization": f"Bearer {tok_priv}"}
    h_blk = {"Authorization": f"Bearer {tok_blk}"}

    # Follow public user (ACCEPTED), request private user (PENDING), block blk_dev
    assert (await client.post("/api/v1/users/pub_dev/follow", headers=h_me)).status_code == 201
    assert (await client.post("/api/v1/users/priv_dev/follow", headers=h_me)).status_code == 201
    assert (await client.post("/api/v1/users/blk_dev/block", headers=h_me)).status_code == 201

    # Posts:
    # 1. me_dev published + draft + deleted
    p_me = (
        await client.post(
            "/api/v1/posts/",
            headers=h_me,
            json={"post_type": "TEXT", "content": "My published post"},
        )
    ).json()["id"]
    await client.post(
        "/api/v1/posts/",
        headers=h_me,
        json={"post_type": "TEXT", "content": "My draft", "status": "DRAFT"},
    )
    p_del = (
        await client.post(
            "/api/v1/posts/",
            headers=h_me,
            json={"post_type": "TEXT", "content": "Deleted post"},
        )
    ).json()["id"]
    await client.delete(f"/api/v1/posts/{p_del}", headers=h_me)

    # 2. pub_dev published (2 posts for pagination)
    p_pub1 = (
        await client.post(
            "/api/v1/posts/",
            headers=h_pub,
            json={"post_type": "TEXT", "content": "Pub post 1"},
        )
    ).json()["id"]
    p_pub2 = (
        await client.post(
            "/api/v1/posts/",
            headers=h_pub,
            json={"post_type": "TEXT", "content": "Pub post 2"},
        )
    ).json()["id"]

    # 3. priv_dev (pending follow -> excluded!)
    await client.post(
        "/api/v1/posts/",
        headers=h_priv,
        json={"post_type": "TEXT", "content": "Private secret"},
    )

    # 4. blk_dev (blocked -> excluded!)
    await client.post(
        "/api/v1/posts/",
        headers=h_blk,
        json={"post_type": "TEXT", "content": "Blocked user post"},
    )

    # Following feed should contain [p_pub2, p_pub1, p_me] in chronological desc order
    f_p1 = await client.get("/api/v1/feed/following?limit=2", headers=h_me)
    assert f_p1.status_code == 200
    assert len(f_p1.json()["items"]) == 2
    assert f_p1.json()["has_more"] is True

    f_p2 = await client.get(
        f"/api/v1/feed/following?limit=2&cursor={f_p1.json()['next_cursor']}",
        headers=h_me,
    )
    assert f_p2.status_code == 200
    assert len(f_p2.json()["items"]) == 1
    assert f_p2.json()["has_more"] is False

    all_ids = [i["id"] for i in f_p1.json()["items"]] + [i["id"] for i in f_p2.json()["items"]]
    assert all_ids == [p_pub2, p_pub1, p_me]
    assert len(set(all_ids)) == 3  # no duplicates across pages

    # Latest feed unauthenticated excludes private & draft & deleted (includes me_dev, pub_dev, blk_dev)
    latest_anon = await client.get("/api/v1/feed/latest")
    assert latest_anon.status_code == 200
    anon_contents = {i["content"] for i in latest_anon.json()["items"]}
    assert "Private secret" not in anon_contents
    assert "My draft" not in anon_contents
    assert "Deleted post" not in anon_contents

    # Latest feed authenticated as me_dev excludes blocked blk_dev
    latest_me = await client.get("/api/v1/feed/latest", headers=h_me)
    me_contents = {i["content"] for i in latest_me.json()["items"]}
    assert "Blocked user post" not in me_contents

    # Invalid cursor -> 400
    assert (
        await client.get("/api/v1/feed/following?cursor=bad_cursor", headers=h_me)
    ).status_code == 400


async def test_for_you_ranking_and_projects_skill_filter(feed_env) -> None:
    """Verify For You ranks shared skills/engagement higher and Projects filters by skill."""
    _, client, email_sender, sf = feed_env
    _, tok_me = await _create_user(client, email_sender, sf, email="fy_me@ex.com", username="fy_me")
    _, tok_followed = await _create_user(
        client, email_sender, sf, email="fy_fol@ex.com", username="fy_followed"
    )
    _, tok_rust = await _create_user(
        client, email_sender, sf, email="fy_rust@ex.com", username="fy_rust"
    )
    _, tok_py = await _create_user(
        client, email_sender, sf, email="fy_py@ex.com", username="fy_py"
    )

    h_me = {"Authorization": f"Bearer {tok_me}"}
    h_fol = {"Authorization": f"Bearer {tok_followed}"}
    h_rust = {"Authorization": f"Bearer {tok_rust}"}
    h_py = {"Authorization": f"Bearer {tok_py}"}

    # Give fy_me skill "Python"
    await client.put(
        "/api/v1/profiles/me/skills",
        headers=h_me,
        json={"skills": [{"name": "Python", "proficiency": "EXPERT"}]},
    )

    # Follow fy_followed so their posts are excluded from For You
    await client.post("/api/v1/users/fy_followed/follow", headers=h_me)
    await client.post(
        "/api/v1/posts/",
        headers=h_fol,
        json={"post_type": "TEXT", "content": "Followed user post"},
    )

    # Rust text post (no shared skill, lower rank)
    rust_post = (
        await client.post(
            "/api/v1/posts/",
            headers=h_rust,
            json={"post_type": "TEXT", "content": "Hello Rust"},
        )
    ).json()["id"]

    # Python project showcase post (shared skill + project bonus + like)
    py_proj = (
        await client.post(
            "/api/v1/posts/projects",
            headers=h_py,
            json={
                "content": "FastAPI async engine",
                "project_details": {
                    "title": "PyEngine",
                    "description": "High-performance async backend.",
                    "technologies": ["Python", "FastAPI"],
                },
            },
        )
    ).json()["id"]
    await client.post(f"/api/v1/posts/{py_proj}/like", headers=h_rust)

    # For You feed: excludes followed user, ranks py_proj above rust_post
    fy_p1 = await client.get("/api/v1/feed/for-you?limit=1", headers=h_me)
    assert fy_p1.status_code == 200
    assert fy_p1.json()["items"][0]["id"] == py_proj
    assert fy_p1.json()["has_more"] is True

    fy_p2 = await client.get(
        f"/api/v1/feed/for-you?limit=1&cursor={fy_p1.json()['next_cursor']}",
        headers=h_me,
    )
    assert fy_p2.status_code == 200
    assert fy_p2.json()["items"][0]["id"] == rust_post
    assert fy_p2.json()["has_more"] is False

    # Projects feed filtered by skill=python
    proj_py = await client.get("/api/v1/feed/projects?skill=python")
    assert proj_py.status_code == 200
    assert [i["id"] for i in proj_py.json()["items"]] == [py_proj]

    proj_go = await client.get("/api/v1/feed/projects?skill=golang")
    assert proj_go.status_code == 200
    assert proj_go.json()["items"] == []
