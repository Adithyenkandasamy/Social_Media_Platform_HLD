# AGENTS.md

Project-wide engineering instructions for AI coding agents and contributors working on this developer-focused social networking platform.

---

## 1. Project Overview

A production-oriented developer social networking platform combining:
- Instagram-style visual content sharing (architecture diagrams, UI screenshots, setup photos, code snippets).
- Twitter-style text-based social interactions (short technical posts, threads, replies, likes).

**Architecture:** Modular Monolith (Python 3.12+ / FastAPI backend + Next.js / TypeScript / Tailwind CSS frontend + PostgreSQL + Redis). Do **not** split into microservices.

---

## 2. Core Engineering Rules

1. **Understand before implementing:** Inspect existing files, schemas, and contracts before writing code.
2. **Phase-gated workflow:** Follow the approved implementation phases sequentially. Before implementing any major module, explain:
   - Architecture & module boundaries
   - Dependencies
   - Database changes (Alembic migrations)
   - API contracts (Pydantic schemas & routes)
   - Implementation steps
   Wait for explicit approval before writing major module code.
3. **Scope discipline:** Implement only approved MVP modules. Do not implement future modules (Search, Notifications, Explore, Video, DMs, Recommendations) unless explicitly approved.
4. **No silent architectural drift:** Never silently alter existing architectural decisions, layer boundaries, or schema contracts.
5. **No unnecessary abstractions or dependencies:** Every new dependency or abstraction must have a clear, concrete use case.

---

## 3. Backend Layering & Boundaries

The backend (`backend/app/`) follows a strict 5-layer modular monolith architecture:

1. **API Layer (`app/api/`):**
   - HTTP routing, request parsing, Pydantic validation, auth dependencies, HTTP status codes.
   - Must NOT contain business logic or direct SQLAlchemy queries.
2. **Service Layer (`app/services/`):**
   - Business rules, orchestration, transaction boundaries, domain error raising.
   - Must NOT depend on FastAPI `Request`/`Response` objects or HTTP details.
3. **Repository Layer (`app/repositories/`):**
   - Encapsulates async SQLAlchemy 2.0 queries and persistence operations.
   - Must NOT contain business logic or HTTP exceptions.
4. **Domain / Model Layer (`app/models/`, `app/schemas/`):**
   - SQLAlchemy ORM models (`app/models/`) with explicit constraints, indexes, and foreign keys.
   - Pydantic v2 schemas (`app/schemas/`) for request/response validation and serialization.
5. **Infrastructure Layer (`app/infrastructure/`, `app/core/`):**
   - Configuration (`pydantic-settings`), async PostgreSQL engine/session pool, Redis client, security primitives (Argon2, JWT), logging.

**Import direction:** `API -> Service -> Repository -> Model/Infrastructure`. Avoid circular imports.

---

## 4. Coding Standards (Backend)

- **Python:** 3.12+ with full type hints on all functions, methods, and class attributes.
- **Async:** Use `async def` and `asyncpg` / `redis.asyncio` for I/O-bound operations.
- **Linting & Typing:** All code must pass `ruff check`, `ruff format --check`, and `mypy`.
- **Docstrings:** Write concise docstrings for all modules, classes, and public functions. Comment the *why*, not the *what*.
- **Error Handling:** Raise explicit domain exceptions in services; map them to structured HTTP error responses in centralized exception handlers. Never swallow exceptions silently.
- **No Placeholders:** Do not leave `TODO`, `pass`, or stub implementations in completed modules.

---

## 5. Database & Migrations

- Use **SQLAlchemy 2.0** (`Mapped`, `mapped_column`, `AsyncSession`) with `asyncpg`.
- **Never** use `Base.metadata.create_all()` in production or as a schema management strategy.
- **Every** schema change must go through an **Alembic** migration (`alembic revision --autogenerate` reviewed manually).
- Define explicit foreign keys, unique constraints, check constraints, and indexes.
- Configure explicit connection pooling (`pool_size`, `max_overflow`, `pool_pre_ping`).

---

## 6. Redis Usage Policy

- Redis is used strictly for caching, rate limiting, temporary verification tokens, and short-lived session/revocation state.
- Redis must **never** be the primary persistent data store.
- Every key written to Redis must have an explicit TTL / expiration policy.
- Use consistent key prefixes (e.g., `rl:`, `verify:`, `revoked:`, `cache:`).

---

## 7. Security Rules

- Never hardcode secrets, credentials, API keys, or JWT signing keys.
- Hash passwords exclusively with **Argon2**.
- Validate all incoming payloads with Pydantic v2; enforce strict field lengths and types.
- Protect against unauthorized resource access (verify ownership/roles in services).
- Never expose database or Redis ports in production Docker Compose configurations.

---

## 8. Testing Standards

- Framework: **Pytest** (`pytest`, `pytest-asyncio`, `httpx`).
- Test categories: unit, service, repository, integration, API, and authentication tests.
- Always run tests against an **isolated test database**—never against development or production databases.
- Write tests alongside each module. Never claim tests pass without actually running them and observing all assertions pass.

---

## 9. Documentation

Keep `README.md`, `AGENTS.md`, `SKILLS.md`, and `docs/` synchronized whenever architectural decisions, API contracts, or infrastructure setups change.
