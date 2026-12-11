# Developer Social Networking Platform

A production-oriented, developer-focused social networking platform combining Instagram-style visual content sharing with Twitter-style text-based interactions.

---

## Tech Stack

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (asyncpg), Alembic, HTTPX, Pytest, Ruff, MyPy
- **Frontend:** Next.js, TypeScript, Tailwind CSS
- **Data & Caching:** PostgreSQL 16, Redis 7
- **Infrastructure:** Docker, Docker Compose

---

## Architecture

The backend is structured as a **modular monolith** with strict layer separation:

1. **API Layer** (`backend/app/api/`) — HTTP routing, request validation, auth dependencies
2. **Service Layer** (`backend/app/services/`) — Business logic and transaction orchestration
3. **Repository Layer** (`backend/app/repositories/`) — Async SQLAlchemy database queries
4. **Domain / Model Layer** (`backend/app/models/`, `backend/app/schemas/`) — ORM models and Pydantic v2 contracts
5. **Infrastructure Layer** (`backend/app/infrastructure/`, `backend/app/core/`) — DB/Redis clients, config, security

---

## Project Structure

```text
.
├── AGENTS.md                   # Project-wide AI & contributor engineering rules
├── SKILLS.md                   # Reusable engineering patterns and standards
├── README.md                   # Project documentation
├── .env.example                # Environment variable template
├── .gitignore                  # Git ignore rules
├── docker-compose.yml          # Base Docker Compose service definitions
├── docker-compose.dev.yml      # Development overrides (hot-reload, local ports)
├── docker-compose.prod.yml     # Production overrides (hardened, no DB/Redis port exposure)
├── backend/
│   ├── Dockerfile              # Multi-stage backend Dockerfile (dev & prod)
│   ├── .dockerignore
│   ├── pyproject.toml          # Python dependencies & tool config (ruff, mypy, pytest)
│   └── app/
│       ├── main.py             # ASGI entry point
│       ├── factory.py          # FastAPI application factory
│       ├── api/
│       │   ├── health.py       # /health/live and /health/ready probes
│       │   └── v1/
│       │       └── router.py   # Central /api/v1 router
│       ├── core/
│       │   ├── config.py       # Pydantic Settings configuration
│       │   ├── exceptions.py   # Domain exceptions & global handlers
│       │   ├── lifecycle.py    # FastAPI lifespan startup/shutdown
│       │   ├── logging.py      # Structured logging + correlation IDs
│       │   └── middleware.py   # RequestID, Timing, and CORS middleware
│       ├── infrastructure/
│       │   ├── database.py     # Async SQLAlchemy engine, session factory, dependency
│       │   ├── redis.py        # Async Redis pool, client lifecycle, health check
│       │   └── cache.py        # Minimal JSON-serialized RedisCache service
│       ├── models/
│       │   └── base.py         # SQLAlchemy 2.0 DeclarativeBase + naming conventions
│       ├── repositories/       # Data access layer
│       ├── schemas/            # Pydantic v2 schemas
│       ├── services/           # Business logic layer
│       └── tests/              # Pytest test suite
├── frontend/
│   ├── Dockerfile              # Multi-stage frontend Dockerfile (dev & prod)
│   ├── .dockerignore
│   ├── package.json            # Next.js / TypeScript / Tailwind dependencies
│   └── src/                    # Frontend application source
└── docs/                       # Architecture, API, and DB documentation
```

---

## Docker Setup

### 1. Configure Environment

Copy `.env.example` to `.env` and fill in secure values:

```bash
cp .env.example .env
```

### 2. Development Mode

Starts `postgres`, `redis`, `backend` (with hot-reload), and `frontend` (with dev server):

```bash
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

### 3. Production Mode

Starts all services using production targets, `unless-stopped` restart policies, and internal-only networking for `postgres` and `redis`:

```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

### 4. Inspect & Validate

```bash
# Validate merged compose configuration
docker-compose -f docker-compose.yml -f docker-compose.dev.yml config
docker-compose -f docker-compose.yml -f docker-compose.prod.yml config

# Check service status and health
docker-compose -f docker-compose.yml -f docker-compose.dev.yml ps
```

---

## Backend Development & Testing

### Local Development Server

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Environment Configuration

Configuration is managed via `Settings` in `backend/app/core/config.py` using `pydantic-settings`:
- Reads from environment variables and `.env`.
- Enforces strict production checks (`DEBUG=False`, non-wildcard `CORS_ORIGINS`, non-placeholder `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, and `REDIS_PASSWORD`).
- Secrets use `SecretStr` and are never exposed in logs or API responses.

### Running Tests & Quality Checks

```bash
cd backend
pytest -v
ruff check .
ruff format --check .
mypy app
```

### Database & Alembic Migrations

- **Async Engine:** `create_async_engine` with `asyncpg`, configured via `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`, and `DB_POOL_PRE_PING`.
- **Sessions:** `async_sessionmaker` (`expire_on_commit=False`) injected per request via `get_db_session`, with automatic rollback on exception and no auto-commit on reads.
- **Base Model:** `app.models.Base` (`DeclarativeBase` with explicit constraint naming conventions).
- **Redis & Cache:** `redis.asyncio` connection pool managed in `lifespan`, paired with `RedisCache` (`SET`, `GET`, `DELETE`, `EXISTS`, `EXPIRE`, `TTL`).

```bash
cd backend
# Create a new autogenerated migration
alembic revision --autogenerate -m "describe_change"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# Generate SQL offline without a live DB connection
alembic upgrade head --sql
```

### Authentication & Identity Management

- **Transport Strategy:** Short-lived JWT access tokens (`Authorization: Bearer`) + opaque refresh tokens stored in `HttpOnly`, `SameSite=Lax` cookies (`Secure` in production) scoped to `/api/v1/auth`, paired with a double-submit `csrf_token` cookie + `X-CSRF-Token` header for `/refresh` and `/logout`. `AuthService` remains transport-independent so future mobile clients can reuse it.
- **Password & Token Security:** Argon2id password hashing (`argon2-cffi`); SHA-256 hashed opaque refresh, verification, and password-reset tokens (never stored plaintext).
- **Refresh Rotation & Reuse Detection:** `POST /api/v1/auth/refresh` atomically claims the session via conditional `UPDATE ... WHERE revoked_at IS NULL` + `SELECT ... FOR UPDATE`. Reuse of a revoked token immediately revokes the entire `family_id`.
- **Rate Limiting:** Atomic Redis Lua counters (`rl:{scope}:{ip}`) on registration, verification, login, forgot-password, and reset-password, failing securely with HTTP `503` if Redis is unavailable.
- **Endpoints (`/api/v1/auth`):** `POST /register`, `POST /verify-email`, `POST /login`, `POST /refresh`, `POST /logout`, `POST /logout-all`, `GET /sessions`, `DELETE /sessions/{session_id}`, `POST /forgot-password`, `POST /reset-password`.

### Developer Profile Management

- **Models & Relationships:**
  - `DeveloperProfile` (`developer_profiles`): 1:1 with `User` (`user_id` unique FK `ON DELETE CASCADE`), storing `full_name`, `headline`, `bio`, `avatar_url`, `location`, `github_url`, `linkedin_url`, `portfolio_url`, `website_url`.
  - `Skill` & `UserSkill` (`skills`, `user_skills`): Normalized skill catalog (`normalized_name` unique) with per-user `SkillProficiency` (`BEGINNER`, `INTERMEDIATE`, `ADVANCED`, `EXPERT`) and unique `(user_id, skill_id)` constraint.
  - `DeveloperExperience` (`developer_experiences`): Multi-entry work/open-source history with `EmploymentType`, date-range and `is_current` check constraints, ordered with current roles first.
  - `DeveloperEducation` (`developer_educations`): Multi-entry education history with date-range check constraints.
- **Profile Completion:** Dynamically computed in `ProfileService` across 8 criteria (`full_name`, `headline`, `bio`, `avatar_url`, `skills`, `github_or_portfolio_url`, `experience`, `education`) without storing stale percentages.
- **Endpoints (`/api/v1/profiles`):**
  - `GET /me`, `PUT /me` (private profile + completion)
  - `GET /{username}` (public profile only; no email or auth metadata)
  - `GET /me/skills`, `PUT /me/skills` (atomic skill replacement)
  - `GET /me/experience`, `POST /me/experience`, `PUT /me/experience/{experience_id}`, `DELETE /me/experience/{experience_id}`
  - `GET /me/education`, `POST /me/education`, `PUT /me/education/{education_id}`, `DELETE /me/education/{education_id}`

### Posts, Project Showcases & Media Storage

- **Models & Relationships:**
  - `Post` (`posts`): Supports `TEXT`, `MEDIA`, and `PROJECT` types, `DRAFT`/`PUBLISHED` status, and soft deletion (`deleted_at`).
  - `PostMedia` (`post_media`): Stores object storage keys, `MediaType` (`IMAGE`), `mime_type`, `file_size`, `width`, `height`, `position`, and `alt_text` (no binary blobs in PostgreSQL).
  - `ProjectDetails` (`project_details`) & `ProjectSkill` (`project_skills`): 1:1 project metadata on `PROJECT` posts reusing canonical `Skill` records.
- **Storage & Media Security:**
  - `StorageProvider` abstraction with `LocalStorageProvider` (development, strict path-traversal confinement) and `S3StorageProvider` (`aioboto3` + presigned URLs for production).
  - Strict binary validation via magic-byte signatures + Pillow (`JPEG`, `PNG`, `WEBP` only; SVG rejected), configurable max file size (`10 MiB` default) and max dimensions (`4096x4096`), random UUID storage keys, and compensating storage cleanup if DB persistence fails.
- **Endpoints (`/api/v1/posts` & `/api/v1/users`):**
  - `POST /api/v1/posts/`, `POST /api/v1/posts/projects`
  - `GET /api/v1/posts/{post_id}`, `PUT /api/v1/posts/{post_id}`, `DELETE /api/v1/posts/{post_id}`
  - `POST /api/v1/posts/{post_id}/media`, `DELETE /api/v1/posts/{post_id}/media/{media_id}`
  - `GET /api/v1/users/{username}/posts` (keyset cursor pagination)

### Follow System & Social Graph

- **Models & Constraints:**
  - `User.is_private`: Controls public (`ACCEPTED` immediately) vs. private (`PENDING` request) follow behavior.
  - `Follow` (`follows`): `follower_id`, `followed_id`, `status` (`PENDING`/`ACCEPTED`), `accepted_at`, unique `(follower_id, followed_id)`, check constraint `follower_id != followed_id`, and composite indexes on `(followed_id, status)` and `(follower_id, status)`.
  - `Block` (`blocks`): `blocker_id`, `blocked_id`, unique `(blocker_id, blocked_id)`, check constraint `blocker_id != blocked_id`.
- **Blocking & Concurrency:** Blocking atomically removes any follow/pending request in both directions and prevents future follows; unblocking does not restore prior follows. Accepting/rejecting pending requests uses atomic conditional `UPDATE`/`DELETE` (`WHERE status = 'PENDING'`) + row locking.
- **Endpoints (`/api/v1`):**
  - `POST /users/{username}/follow`, `DELETE /users/{username}/follow`
  - `GET /follow-requests`, `POST /follow-requests/{request_id}/accept`, `POST /follow-requests/{request_id}/reject`
  - `GET /users/{username}/followers`, `GET /users/{username}/following`, `GET /users/{username}/follow-status`
  - `POST /users/{username}/block`, `DELETE /users/{username}/block`, `GET /users/me/blocks`

### Likes & Comments

- **Models:**
  - `PostLike` (`post_likes`): Unique `(user_id, post_id)` constraint with indexes on `user_id` and `post_id`.
  - `Comment` (`comments`): Self-referencing `parent_id` (enforcing single-level replies in service layer), soft deletion (`deleted_at`), and composite index `(post_id, parent_id, created_at)`. Deleted parent comments with active replies are returned as `[deleted]` placeholders to preserve thread integrity.
- **Performance & Privacy:**
  - `PostResponse` includes `like_count`, `comment_count`, and `is_liked` computed via batch SQL `GROUP BY` / `IN` queries (zero N+1 queries).
  - Shared `ensure_can_access_post` / `ensure_can_view_user_content` helpers enforce `User.is_private` and bidirectional `Block` rules consistently across posts, likes, and comments.
- **Endpoints (`/api/v1`):**
  - `POST /posts/{post_id}/like`, `DELETE /posts/{post_id}/like`, `GET /posts/{post_id}/likes`
  - `POST /posts/{post_id}/comments`, `GET /posts/{post_id}/comments`
  - `PUT /comments/{comment_id}`, `DELETE /comments/{comment_id}`

### Personalized Feed System

- **Feed Types (`/api/v1/feed`):**
  - `GET /feed/following`: Chronological posts from `ACCEPTED` follows + viewer's own published posts.
  - `GET /feed/for-you`: Deterministic SQL-ranked discovery feed outside the user's following list (using configurable `FeedRankingWeights`: recency buckets, shared skills, post type bonus, likes, and comments) with keyset `(score, created_at, id)` pagination.
  - `GET /feed/latest`: Chronological accessible published posts.
  - `GET /feed/projects`: Published `PROJECT` posts with optional `?skill=<name>` filter.
- **Indexes & Performance:** Composite indexes on `posts` (`ix_posts_feed_published_created`, `ix_posts_user_published_created`, `ix_posts_type_published_created`) via migration `0006_feed_indexes`, plus eager-loaded relationships and batch like/comment counts.

### Search & Explore

- **PostgreSQL Search & Indexes (`0007_search_explore`):** Uses PostgreSQL Full-Text Search (`to_tsvector`/`plainto_tsquery`) + `pg_trgm` GIN trigram indexes (`ix_users_username_trgm`, `ix_developer_profiles_full_name_trgm`, `ix_developer_profiles_fts`, `ix_skills_normalized_name_trgm`, `ix_posts_content_fts`, `ix_project_details_fts`).
- **Services:** Dedicated `DeveloperSearchService`, `PostSearchService`, `ProjectSearchService`, `TechnologySearchService`, `SearchSuggestionService`, `SearchHistoryService`, and `ExploreService`.
- **Search History:** Private `search_history` table capped at 50 entries per user (`POST/GET/DELETE /api/v1/search/history`).
- **Endpoints (`/api/v1`):**
  - `GET /search/developers`, `GET /search/posts`, `GET /search/projects`, `GET /search/technologies`, `GET /search/suggestions`
  - `POST/GET/DELETE /search/history`
  - `GET /explore/developers`, `GET /explore/posts`, `GET /explore/projects`

### Notification System

- **Model (`0008_notifications`):** `Notification` (`notifications`) supporting `FOLLOW`, `FOLLOW_REQUEST`, `FOLLOW_ACCEPTED`, `POST_LIKE`, `POST_COMMENT`, `COMMENT_REPLY`, and `MENTION`, indexed on `recipient_id`, `(recipient_id, created_at)`, `(recipient_id, is_read)`, and `notification_type`.
- **Transaction Safety & Redis:** Notifications are flushed inside the triggering domain transaction (so failed likes/comments/follows never leave orphan notifications). Unread counts use Redis cache-aside (`cache:notif:unread:{user_id}`) with explicit invalidation on create, read, delete, and clear; PostgreSQL remains the source of truth.
- **Endpoints (`/api/v1/notifications`):** `GET /`, `GET /unread-count`, `PATCH /read-all`, `PATCH /{notification_id}/read`, `DELETE /{notification_id}`, `DELETE /`.

### API Documentation & Health Endpoints

When `ENVIRONMENT` is not `production`:
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **OpenAPI JSON:** `http://localhost:8000/api/v1/openapi.json`

Health probes:
- `GET /health/live` — Process liveness check (`200 OK`).
- `GET /health/ready` — Dependency readiness check (`503 Service Unavailable` until DB & Redis are integrated).

---

## Development Roadmap

- [x] Phase 1: Project initialization
- [x] Phase 2: Docker environment
- [x] Phase 3: Backend foundation
- [x] Phase 4: Database integration
- [x] Phase 5: Authentication
- [x] Phase 6: Developer profiles
- [x] Phase 7: Posts (Text, Media, Project)
- [x] Phase 8: Social interactions (Follow, Likes, Comments)
- [x] Phase 9: Home feed
- [ ] Phase 10: Remaining MVP modules
- [ ] Phase 11: Frontend integration
- [ ] Phase 12: Testing and optimization
