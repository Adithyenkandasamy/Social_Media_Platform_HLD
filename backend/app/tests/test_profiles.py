"""Tests for developer profiles, skills, experience, education, and completion."""

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
import uuid

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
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
from app.models import Base, Skill, SkillProficiency, User, UserSkill
from app.tests.auth_fakes import FakeAuthRedis


@pytest.fixture()
async def profile_env(tmp_path: Path) -> AsyncIterator[
    tuple[FastAPI, AsyncClient, DevEmailSender, async_sessionmaker[AsyncSession]]
]:
    """Create an isolated app with SQLite AsyncSession for profile tests."""
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="test",
        DEBUG=False,
        LOG_LEVEL="WARNING",
        CORS_ORIGINS=["http://localhost:3000"],
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        RATE_LIMIT_REGISTER_LIMIT=50,
        RATE_LIMIT_LOGIN_LIMIT=50,
        RATE_LIMIT_VERIFY_EMAIL_LIMIT=50,
    )
    db_file = tmp_path / "profile_test.db"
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


async def _create_verified_user_token(
    client: AsyncClient,
    email_sender: DevEmailSender,
    *,
    email: str,
    username: str,
) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "StrongPass1!"},
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]

    verify_token = email_sender.outbox[-1].token
    assert verify_token is not None
    v_resp = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert v_resp.status_code == 200

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass1!"},
    )
    assert login.status_code == 200
    return user_id, login.json()["access_token"]


async def test_profile_crud_public_and_unauthenticated(profile_env) -> None:
    """Verify profile retrieval, update, public view, 404, and 401."""
    _, client, email_sender, _ = profile_env

    # Unauthenticated access rejected
    unauth = await client.get("/api/v1/profiles/me")
    assert unauth.status_code == 401

    _, token = await _create_verified_user_token(
        client, email_sender, email="ada@example.com", username="ada_lovelace"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Initial empty profile (0% completion)
    me_initial = await client.get("/api/v1/profiles/me", headers=headers)
    assert me_initial.status_code == 200
    assert me_initial.json()["username"] == "ada_lovelace"
    assert me_initial.json()["completion"]["percentage"] == 0

    # Update profile
    update_resp = await client.put(
        "/api/v1/profiles/me",
        headers=headers,
        json={
            "full_name": "Ada Lovelace",
            "headline": "Systems & Compiler Engineer",
            "bio": "Building analytical engines.",
            "avatar_url": "https://example.com/ada.png",
            "location": "London, UK",
            "github_url": "https://github.com/ada",
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["full_name"] == "Ada Lovelace"
    assert updated["github_url"] == "https://github.com/ada"
    assert updated["completion"]["percentage"] == 62  # 5 of 8 fields

    # Public profile returns only public fields
    pub = await client.get("/api/v1/profiles/ada_lovelace")
    assert pub.status_code == 200
    pub_json = pub.json()
    assert pub_json["username"] == "ada_lovelace"
    assert pub_json["full_name"] == "Ada Lovelace"
    assert "email" not in pub_json
    assert "user_id" not in pub_json
    assert "completion" not in pub_json

    # Unknown username -> 404
    missing = await client.get("/api/v1/profiles/unknown_dev")
    assert missing.status_code == 404


async def test_skills_add_replace_update_remove_and_duplicates(profile_env) -> None:
    """Verify skills normalization, duplicate rejection, and atomic replacement."""
    _, client, email_sender, session_factory = profile_env
    user_id, token = await _create_verified_user_token(
        client, email_sender, email="skills@example.com", username="skill_dev"
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Add skills
    r1 = await client.put(
        "/api/v1/profiles/me/skills",
        headers=headers,
        json={
            "skills": [
                {"name": "  Python ", "proficiency": "EXPERT"},
                {"name": "FastAPI", "proficiency": "ADVANCED"},
            ]
        },
    )
    assert r1.status_code == 200
    skills = r1.json()["skills"]
    assert len(skills) == 2
    assert {s["normalized_name"] for s in skills} == {"python", "fastapi"}

    # Duplicate skills in payload -> 422
    dup_payload = await client.put(
        "/api/v1/profiles/me/skills",
        headers=headers,
        json={
            "skills": [
                {"name": "Python", "proficiency": "EXPERT"},
                {"name": "python", "proficiency": "BEGINNER"},
            ]
        },
    )
    assert dup_payload.status_code == 422

    # Update proficiency and remove FastAPI atomically
    r2 = await client.put(
        "/api/v1/profiles/me/skills",
        headers=headers,
        json={"skills": [{"name": "Python", "proficiency": "INTERMEDIATE"}]},
    )
    assert r2.status_code == 200
    assert len(r2.json()["skills"]) == 1
    assert r2.json()["skills"][0]["proficiency"] == "INTERMEDIATE"

    # Verify GET /me/skills
    r_get = await client.get("/api/v1/profiles/me/skills", headers=headers)
    assert r_get.status_code == 200
    assert len(r_get.json()["skills"]) == 1

    # Verify DB-level unique constraint prevents duplicate UserSkill rows
    skill_id = uuid.UUID(r_get.json()["skills"][0]["id"])
    async with session_factory() as db:
        db.add(
            UserSkill(
                user_id=uuid.UUID(user_id),
                skill_id=skill_id,
                proficiency=SkillProficiency.EXPERT,
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()
        await db.rollback()


async def test_experience_crud_validation_and_ownership(profile_env) -> None:
    """Verify experience CRUD, date validation, ordering, and ownership checks."""
    _, client, email_sender, _ = profile_env
    _, token_a = await _create_verified_user_token(
        client, email_sender, email="exp_a@example.com", username="exp_dev_a"
    )
    _, token_b = await _create_verified_user_token(
        client, email_sender, email="exp_b@example.com", username="exp_dev_b"
    )
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Invalid date range (end_date < start_date)
    bad_dates = await client.post(
        "/api/v1/profiles/me/experience",
        headers=headers_a,
        json={
            "company": "Acme",
            "role": "Backend Engineer",
            "employment_type": "FULL_TIME",
            "start_date": "2024-05-01",
            "end_date": "2024-01-01",
            "is_current": False,
        },
    )
    assert bad_dates.status_code == 422

    # Invalid current state (is_current=True with end_date)
    bad_current = await client.post(
        "/api/v1/profiles/me/experience",
        headers=headers_a,
        json={
            "company": "Acme",
            "role": "Backend Engineer",
            "employment_type": "FULL_TIME",
            "start_date": "2024-01-01",
            "end_date": "2024-06-01",
            "is_current": True,
        },
    )
    assert bad_current.status_code == 422

    # Create past and current experiences
    past = await client.post(
        "/api/v1/profiles/me/experience",
        headers=headers_a,
        json={
            "company": "OldCorp",
            "role": "Junior Dev",
            "employment_type": "FULL_TIME",
            "start_date": "2021-01-01",
            "end_date": "2023-01-01",
            "is_current": False,
        },
    )
    assert past.status_code == 201
    past_id = past.json()["id"]

    current = await client.post(
        "/api/v1/profiles/me/experience",
        headers=headers_a,
        json={
            "company": "NewCorp",
            "role": "Senior Dev",
            "employment_type": "FULL_TIME",
            "start_date": "2023-02-01",
            "is_current": True,
        },
    )
    assert current.status_code == 201

    # List ordered: current first
    listed = await client.get("/api/v1/profiles/me/experience", headers=headers_a)
    assert listed.status_code == 200
    assert listed.json()["experiences"][0]["company"] == "NewCorp"

    # Unauthorized ownership by user B -> 403
    forbid_put = await client.put(
        f"/api/v1/profiles/me/experience/{past_id}",
        headers=headers_b,
        json={
            "company": "Hacked",
            "role": "Hacker",
            "employment_type": "CONTRACT",
            "start_date": "2021-01-01",
            "end_date": "2023-01-01",
            "is_current": False,
        },
    )
    assert forbid_put.status_code == 403

    forbid_del = await client.delete(
        f"/api/v1/profiles/me/experience/{past_id}",
        headers=headers_b,
    )
    assert forbid_del.status_code == 403

    # Owner update and delete
    upd = await client.put(
        f"/api/v1/profiles/me/experience/{past_id}",
        headers=headers_a,
        json={
            "company": "OldCorp Updated",
            "role": "Software Engineer",
            "employment_type": "FULL_TIME",
            "start_date": "2021-01-01",
            "end_date": "2023-01-01",
            "is_current": False,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["company"] == "OldCorp Updated"

    deleted = await client.delete(
        f"/api/v1/profiles/me/experience/{past_id}",
        headers=headers_a,
    )
    assert deleted.status_code == 200


async def test_education_crud_validation_and_ownership(profile_env) -> None:
    """Verify education CRUD, date validation, and ownership checks."""
    _, client, email_sender, _ = profile_env
    _, token_a = await _create_verified_user_token(
        client, email_sender, email="edu_a@example.com", username="edu_dev_a"
    )
    _, token_b = await _create_verified_user_token(
        client, email_sender, email="edu_b@example.com", username="edu_dev_b"
    )
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Invalid date range
    bad_edu = await client.post(
        "/api/v1/profiles/me/education",
        headers=headers_a,
        json={
            "institution": "MIT",
            "degree": "B.S.",
            "field_of_study": "Computer Science",
            "start_date": "2024-09-01",
            "end_date": "2020-05-01",
        },
    )
    assert bad_edu.status_code == 422

    created = await client.post(
        "/api/v1/profiles/me/education",
        headers=headers_a,
        json={
            "institution": "MIT",
            "degree": "B.S.",
            "field_of_study": "Computer Science",
            "start_date": "2018-09-01",
            "end_date": "2022-05-01",
        },
    )
    assert created.status_code == 201
    edu_id = created.json()["id"]

    # Unauthorized ownership by user B -> 403
    forbid_put = await client.put(
        f"/api/v1/profiles/me/education/{edu_id}",
        headers=headers_b,
        json={
            "institution": "Other",
            "degree": "M.S.",
            "start_date": "2018-09-01",
        },
    )
    assert forbid_put.status_code == 403

    forbid_del = await client.delete(
        f"/api/v1/profiles/me/education/{edu_id}",
        headers=headers_b,
    )
    assert forbid_del.status_code == 403

    # Owner update, list, delete
    upd = await client.put(
        f"/api/v1/profiles/me/education/{edu_id}",
        headers=headers_a,
        json={
            "institution": "MIT CSAIL",
            "degree": "M.Eng.",
            "field_of_study": "Distributed Systems",
            "start_date": "2018-09-01",
            "end_date": "2023-05-01",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["degree"] == "M.Eng."

    listed = await client.get("/api/v1/profiles/me/education", headers=headers_a)
    assert listed.status_code == 200
    assert len(listed.json()["educations"]) == 1

    deleted = await client.delete(
        f"/api/v1/profiles/me/education/{edu_id}",
        headers=headers_a,
    )
    assert deleted.status_code == 200


async def test_profile_completion_full(profile_env) -> None:
    """Verify profile completion reaches 100% when all 8 criteria are satisfied."""
    _, client, email_sender, _ = profile_env
    _, token = await _create_verified_user_token(
        client, email_sender, email="full@example.com", username="full_dev"
    )
    headers = {"Authorization": f"Bearer {token}"}

    await client.put(
        "/api/v1/profiles/me",
        headers=headers,
        json={
            "full_name": "Grace Hopper",
            "headline": "Compiler Pioneer",
            "bio": "Created COBOL.",
            "avatar_url": "https://example.com/grace.png",
            "portfolio_url": "https://gracehopper.dev",
        },
    )
    await client.put(
        "/api/v1/profiles/me/skills",
        headers=headers,
        json={"skills": [{"name": "COBOL", "proficiency": "EXPERT"}]},
    )
    await client.post(
        "/api/v1/profiles/me/experience",
        headers=headers,
        json={
            "company": "US Navy",
            "role": "Rear Admiral",
            "employment_type": "FULL_TIME",
            "start_date": date(1943, 1, 1).isoformat(),
            "is_current": True,
        },
    )
    await client.post(
        "/api/v1/profiles/me/education",
        headers=headers,
        json={
            "institution": "Yale University",
            "degree": "Ph.D.",
            "field_of_study": "Mathematics",
            "start_date": date(1930, 9, 1).isoformat(),
            "end_date": date(1934, 5, 1).isoformat(),
        },
    )

    me = await client.get("/api/v1/profiles/me", headers=headers)
    assert me.status_code == 200
    completion = me.json()["completion"]
    assert completion["percentage"] == 100
    assert completion["missing_fields"] == []
    assert len(completion["completed_fields"]) == 8
