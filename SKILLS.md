# SKILLS.md

Reusable engineering skills, patterns, and implementation standards for this project.

---

## 1. Modular Monolith Design

- Organize code by layer and feature domain (`auth`, `profiles`, `posts`, `interactions`, `feed`).
- Keep service classes focused and cohesive; split large services by domain responsibility rather than creating god classes.
- Use dependency injection via FastAPI `Depends()` to wire repositories and services cleanly for testability.

---

## 2. Async SQLAlchemy 2.0 & Repository Pattern

- Use `AsyncSession` with `expire_on_commit=False`.
- Encapsulate queries in repository methods accepting `AsyncSession` (or initialized with `session: AsyncSession`).
- Manage transactions at the service/unit-of-work boundary (`async with session.begin():` or explicit commit/rollback in dependency).
- Avoid N+1 queries by using explicit `selectinload()` / `joinedload()` where relationships are needed.
- Always use cursor-based or keyset pagination for feeds and large collections; avoid unbounded `SELECT *`.

---

## 3. Pydantic v2 Validation & Contracts

- Use `model_config = ConfigDict(from_attributes=True)` for ORM-to-schema mapping.
- Separate `Create`, `Update`, `InDB`, and `Response` schemas per domain.
- Enforce strict bounds (`min_length`, `max_length`, regex/patterns, enums) at the schema boundary.
- Use `pydantic-settings` (`BaseSettings`) for environment-driven configuration with fail-fast validation on startup.

---

## 4. Authentication & Token Lifecycle

- **Password hashing:** Argon2id via `argon2-cffi`.
- **Access tokens:** Short-lived JWTs (e.g., 15 minutes) signed with HS256/RS256 from environment secrets.
- **Refresh tokens:** Cryptographically random or JWT-based with rotation on every refresh; store token family/jti state in PostgreSQL/Redis to detect reuse and support revocation on logout.
- **Verification & Password Reset:** Single-use, time-limited tokens stored in Redis with explicit TTL.

---

## 5. Redis Caching & Rate Limiting

- **Rate limiting:** Sliding-window or token-bucket counters in Redis keyed by IP and/or user ID with TTL.
- **Caching:** Cache-aside pattern with explicit TTLs and deterministic invalidation on writes.
- **Resilience:** Define clear timeout and error-handling behavior if Redis is temporarily unavailable.

---

## 6. Testing Strategy

- **Unit tests:** Pure business logic and utility functions with no external I/O.
- **Service tests:** Service logic tested with mocked repositories or in-memory/test DB sessions.
- **Repository & Integration tests:** Executed against an isolated PostgreSQL test database with transactional rollback or per-test schema reset.
- **API tests:** End-to-end HTTP tests using `httpx.AsyncClient` and FastAPI's `ASGITransport` with dependency overrides for test isolation.

---

## 7. Docker & DevOps Hygiene

- Multi-stage Dockerfiles (`base`, `development`, `production`) to minimize production image size and attack surface.
- Run production containers as non-root users.
- Never bake `.env` files, secrets, or credentials into Docker images.
- Separate `docker-compose.dev.yml` (developer ergonomics, hot reload) from `docker-compose.prod.yml` (hardened, no exposed internal data stores, `unless-stopped` restart policies).
- Always define `healthcheck` directives on stateful services (`postgres`, `redis`) and gate `backend` startup with `condition: service_healthy`.
