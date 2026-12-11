"""Tests for PostgreSQL search, suggestions, history, and explore discovery."""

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
async def search_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession for search & explore tests."""
    storage_dir = tmp_path / "search_storage"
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
    db_file = tmp_path / "search_test.db"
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
    is_active: bool = True,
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

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass1!"},
    )
    assert login.status_code == 200
    access_token = login.json()["access_token"]

    if is_private or not is_active:
        async with session_factory() as db:
            await db.execute(
                update(User)
                .where(User.id == user_id)
                .values(is_private=is_private, is_active=is_active)
            )
            await db.commit()

    return user_id, access_token


async def test_developer_search_privacy_blocks_and_pagination(search_env) -> None:
    """Verify developer search across username, profile, skills, privacy, blocks, and paging."""
    _, client, email_sender, sf = search_env
    _, tok_viewer = await _create_user(
        client, email_sender, sf, email="v@ex.com", username="viewer_dev"
    )
    _, tok_ada = await _create_user(
        client, email_sender, sf, email="ada@ex.com", username="ada_systems"
    )
    _, tok_al = await _create_user(
        client, email_sender, sf, email="al@ex.com", username="alan_turing"
    )
    _, tok_priv = await _create_user(
        client, email_sender, sf, email="priv@ex.com", username="ada_private", is_private=True
    )
    _, tok_inact = await _create_user(
        client, email_sender, sf, email="inact@ex.com", username="ada_inactive", is_active=False
    )
    assert tok_inact

    h_viewer = {"Authorization": f"Bearer {tok_viewer}"}
    await client.put(
        "/api/v1/profiles/me",
        headers={"Authorization": f"Bearer {tok_ada}"},
        json={"full_name": "Ada Lovelace", "headline": "Distributed Systems Engineer"},
    )
    await client.put(
        "/api/v1/profiles/me/skills",
        headers={"Authorization": f"Bearer {tok_ada}"},
        json={"skills": [{"name": "Rust", "proficiency": "EXPERT"}]},
    )
    await client.put(
        "/api/v1/profiles/me",
        headers={"Authorization": f"Bearer {tok_al}"},
        json={"full_name": "Alan Turing", "headline": "Systems Theorist"},
    )
    await client.put(
        "/api/v1/profiles/me",
        headers={"Authorization": f"Bearer {tok_priv}"},
        json={"full_name": "Ada Secret"},
    )

    # Search by partial query 'ada' -> excludes private & inactive
    res = await client.get("/api/v1/search/developers?q=ada")
    assert res.status_code == 200
    assert [u["username"] for u in res.json()["items"]] == ["ada_systems"]

    # Search by skill 'rust'
    by_skill = await client.get("/api/v1/search/developers?q=rust")
    assert [u["username"] for u in by_skill.json()["items"]] == ["ada_systems"]

    # Pagination on 'systems' (matches ada_systems and alan_turing)
    p1 = await client.get("/api/v1/search/developers?q=systems&limit=1")
    assert len(p1.json()["items"]) == 1
    assert p1.json()["has_more"] is True
    p2 = await client.get(
        f"/api/v1/search/developers?q=systems&limit=1&cursor={p1.json()['next_cursor']}"
    )
    assert len(p2.json()["items"]) == 1
    assert p2.json()["has_more"] is False

    # Block ada_systems -> excluded for viewer
    await client.post("/api/v1/users/ada_systems/block", headers=h_viewer)
    after_block = await client.get("/api/v1/search/developers?q=ada", headers=h_viewer)
    assert after_block.json()["items"] == []

    # Invalid empty query -> 422
    assert (await client.get("/api/v1/search/developers?q=")).status_code == 422


async def test_post_project_technology_search_and_suggestions(search_env) -> None:
    """Verify post search, project search filters, technology counts, and suggestions."""
    _, client, email_sender, sf = search_env
    _, tok_a = await _create_user(client, email_sender, sf, email="sa@ex.com", username="dev_a")
    h_a = {"Authorization": f"Bearer {tok_a}"}

    await client.put(
        "/api/v1/profiles/me/skills",
        headers=h_a,
        json={"skills": [{"name": "FastAPI", "proficiency": "EXPERT"}]},
    )

    # Text post + draft + deleted
    await client.post(
        "/api/v1/posts/",
        headers=h_a,
        json={"post_type": "TEXT", "content": "Building FastAPI microservices"},
    )
    await client.post(
        "/api/v1/posts/",
        headers=h_a,
        json={"post_type": "TEXT", "content": "FastAPI draft", "status": "DRAFT"},
    )
    del_id = (
        await client.post(
            "/api/v1/posts/",
            headers=h_a,
            json={"post_type": "TEXT", "content": "FastAPI deleted"},
        )
    ).json()["id"]
    await client.delete(f"/api/v1/posts/{del_id}", headers=h_a)

    # Project showcase
    await client.post(
        "/api/v1/posts/projects",
        headers=h_a,
        json={
            "content": "Open source API gateway",
            "project_details": {
                "title": "FastAPI Gateway",
                "description": "Async reverse proxy in Python",
                "github_url": "https://github.com/example/gw",
                "technologies": ["FastAPI", "Python"],
            },
        },
    )

    # Post search (excludes draft & deleted)
    ps = await client.get("/api/v1/search/posts?q=fastapi&sort=latest")
    assert ps.status_code == 200
    assert len(ps.json()["items"]) == 2

    # Post search filtered by post_type=PROJECT
    ps_proj = await client.get("/api/v1/search/posts?q=fastapi&post_type=PROJECT")
    assert len(ps_proj.json()["items"]) == 1
    assert ps_proj.json()["items"][0]["project_details"]["title"] == "FastAPI Gateway"

    # Project search with technology & username filters
    proj_res = await client.get(
        "/api/v1/search/projects?technology=python&username=dev_a"
    )
    assert proj_res.status_code == 200
    assert len(proj_res.json()["items"]) == 1

    # Technology search with developer_count & project_count
    tech_res = await client.get("/api/v1/search/technologies?q=fast")
    assert tech_res.status_code == 200
    assert len(tech_res.json()["items"]) == 1
    tech_item = tech_res.json()["items"][0]
    assert tech_item["normalized_name"] == "fastapi"
    assert tech_item["developer_count"] == 1
    assert tech_item["project_count"] == 1

    # Suggestions: short query (<2 chars) returns empty
    short_sug = await client.get("/api/v1/search/suggestions?q=f")
    assert short_sug.status_code == 200
    assert short_sug.json() == {"developers": [], "technologies": [], "projects": []}

    # Suggestions: >=2 chars returns bounded matches
    sug = await client.get("/api/v1/search/suggestions?q=fast")
    assert sug.status_code == 200
    assert len(sug.json()["technologies"]) == 1
    assert len(sug.json()["projects"]) == 1


async def test_search_history_privacy_and_explore(search_env) -> None:
    """Verify private search history ownership/clearing and explore endpoints."""
    _, client, email_sender, sf = search_env
    _, tok_a = await _create_user(client, email_sender, sf, email="ha@ex.com", username="hist_a")
    _, tok_b = await _create_user(client, email_sender, sf, email="hb@ex.com", username="hist_b")
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # Unauthenticated history rejected
    assert (await client.get("/api/v1/search/history")).status_code == 401

    # Record history for user A
    rec = await client.post(
        "/api/v1/search/history",
        headers=h_a,
        json={"query": "python async", "search_type": "POSTS"},
    )
    assert rec.status_code == 201

    # User B cannot see user A's history
    hist_b = await client.get("/api/v1/search/history", headers=h_b)
    assert hist_b.json()["items"] == []

    hist_a = await client.get("/api/v1/search/history", headers=h_a)
    assert len(hist_a.json()["items"]) == 1
    assert hist_a.json()["items"][0]["query"] == "python async"

    # Clear user A history
    assert (await client.delete("/api/v1/search/history", headers=h_a)).status_code == 200
    hist_a_after = await client.get("/api/v1/search/history", headers=h_a)
    assert hist_a_after.json()["items"] == []

    # Explore endpoints
    await client.post(
        "/api/v1/posts/projects",
        headers=h_a,
        json={
            "content": "Explore me",
            "project_details": {
                "title": "Explore Project",
                "description": "Cool project",
                "technologies": ["Go"],
            },
        },
    )
    exp_devs = await client.get("/api/v1/explore/developers", headers=h_b)
    assert exp_devs.status_code == 200
    assert [u["username"] for u in exp_devs.json()["items"]] == ["hist_a"]

    exp_posts = await client.get("/api/v1/explore/posts", headers=h_b)
    assert exp_posts.status_code == 200
    assert len(exp_posts.json()["items"]) == 1

    exp_projs = await client.get("/api/v1/explore/projects", headers=h_b)
    assert exp_projs.status_code == 200
    assert len(exp_projs.json()["items"]) == 1
