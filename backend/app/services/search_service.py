"""Dedicated search services for developers, posts, projects, technologies, and history."""

import base64
from datetime import datetime
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError
from app.models.post import PostType
from app.models.search import SearchHistory, SearchType
from app.models.user import User
from app.repositories.search_repository import SearchHistoryRepository, SearchRepository
from app.schemas.post import PostListResponse
from app.schemas.search import (
    DeveloperSearchListResponse,
    ProjectSuggestionItem,
    SearchHistoryListResponse,
    SearchSuggestionsResponse,
    TechnologySearchItem,
    TechnologySearchListResponse,
)
from app.schemas.social import SocialUserSummary
from app.services.feed_service import FeedService


def _encode_scored_cursor(score: int, created_at: datetime, record_id: uuid.UUID) -> str:
    raw = f"{score}|{created_at.isoformat()}|{record_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_scored_cursor(cursor: str) -> tuple[int, datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        s, ts, rid = decoded.split("|", 2)
        return int(s), datetime.fromisoformat(ts), uuid.UUID(rid)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _encode_chrono_cursor(created_at: datetime, record_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_chrono_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts, rid = decoded.split("|", 1)
        return datetime.fromisoformat(ts), uuid.UUID(rid)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _encode_tech_cursor(normalized_name: str, skill_id: uuid.UUID) -> str:
    raw = f"{normalized_name}|{skill_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_tech_cursor(cursor: str) -> tuple[str, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        name, sid = decoded.split("|", 1)
        return name, uuid.UUID(sid)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _to_user_summary(user: User) -> SocialUserSummary:
    profile = user.profile
    return SocialUserSummary(
        id=user.id,
        username=user.username,
        full_name=profile.full_name if profile else None,
        headline=profile.headline if profile else None,
        avatar_url=profile.avatar_url if profile else None,
    )


class DeveloperSearchService:
    """Service for searching developer profiles and skills."""

    def __init__(self, *, search_repo: SearchRepository) -> None:
        self._repo = search_repo

    async def search(
        self,
        *,
        query: str,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> DeveloperSearchListResponse:
        """Search developers with relevance ranking and cursor pagination."""
        c_score, c_ts, c_id = (
            _decode_scored_cursor(cursor) if cursor else (None, None, None)
        )
        rows = await self._repo.search_developers_cursor(
            query=query,
            viewer_id=viewer_id,
            limit=limit,
            cursor_score=c_score,
            cursor_created_at=c_ts,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_scored_cursor(page[-1][1], page[-1][0].created_at, page[-1][0].id)
            if has_more and page
            else None
        )
        return DeveloperSearchListResponse(
            items=[_to_user_summary(u) for u, _ in page],
            next_cursor=next_cursor,
            has_more=has_more,
        )


class PostSearchService:
    """Service for searching published posts."""

    def __init__(
        self,
        *,
        search_repo: SearchRepository,
        feed_service: FeedService,
    ) -> None:
        self._repo = search_repo
        self._serializer = feed_service

    async def search(
        self,
        *,
        query: str,
        viewer_id: uuid.UUID | None,
        post_type: PostType | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort: str = "relevance",
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Search accessible published posts with relevance or latest sorting."""
        if sort == "latest":
            c_ts, c_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
            c_score = None
        else:
            c_score, c_ts, c_id = (
                _decode_scored_cursor(cursor) if cursor else (None, None, None)
            )

        rows = await self._repo.search_posts_cursor(
            query=query,
            viewer_id=viewer_id,
            post_type=post_type,
            date_from=date_from,
            date_to=date_to,
            sort=sort,
            limit=limit,
            cursor_score=c_score,
            cursor_created_at=c_ts,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        if has_more and page:
            last_post, last_score = page[-1]
            next_cursor = (
                _encode_chrono_cursor(last_post.created_at, last_post.id)
                if sort == "latest"
                else _encode_scored_cursor(last_score, last_post.created_at, last_post.id)
            )
        else:
            next_cursor = None

        items = await self._serializer._serialize_posts(  # noqa: SLF001
            [p for p, _ in page], viewer_id=viewer_id
        )
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)


class ProjectSearchService:
    """Service for searching published project showcase posts."""

    def __init__(
        self,
        *,
        search_repo: SearchRepository,
        feed_service: FeedService,
    ) -> None:
        self._repo = search_repo
        self._serializer = feed_service

    async def search(
        self,
        *,
        query: str | None = None,
        technology: str | None = None,
        username: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        viewer_id: uuid.UUID | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Search accessible published projects with filters and cursor pagination."""
        c_ts, c_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
        rows = await self._repo.search_projects_cursor(
            query=query,
            technology=technology,
            username=username,
            date_from=date_from,
            date_to=date_to,
            viewer_id=viewer_id,
            limit=limit,
            cursor_created_at=c_ts,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_chrono_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        items = await self._serializer._serialize_posts(page, viewer_id=viewer_id)  # noqa: SLF001
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)


class TechnologySearchService:
    """Service for searching normalized technologies with developer and project counts."""

    def __init__(self, *, search_repo: SearchRepository) -> None:
        self._repo = search_repo

    async def search(
        self,
        *,
        query: str,
        limit: int = 20,
        cursor: str | None = None,
    ) -> TechnologySearchListResponse:
        """Search Skill records and attach batch-aggregated usage counts."""
        c_name, c_id = _decode_tech_cursor(cursor) if cursor else (None, None)
        rows = await self._repo.search_technologies_cursor(
            query=query,
            limit=limit,
            cursor_name=c_name,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_tech_cursor(page[-1].normalized_name, page[-1].id)
            if has_more and page
            else None
        )

        skill_ids = [s.id for s in page]
        dev_counts, proj_counts = await self._repo.get_technology_counts(skill_ids)
        items = [
            TechnologySearchItem(
                id=s.id,
                name=s.name,
                normalized_name=s.normalized_name,
                developer_count=dev_counts.get(s.id, 0),
                project_count=proj_counts.get(s.id, 0),
            )
            for s in page
        ]
        return TechnologySearchListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )


class SearchSuggestionService:
    """Service for bounded autocomplete suggestions across developers, tech, and projects."""

    def __init__(
        self,
        *,
        dev_search: DeveloperSearchService,
        tech_search: TechnologySearchService,
        search_repo: SearchRepository,
    ) -> None:
        self._devs = dev_search
        self._tech = tech_search
        self._repo = search_repo

    async def suggest(
        self,
        *,
        query: str,
        viewer_id: uuid.UUID | None,
        limit: int = 5,
    ) -> SearchSuggestionsResponse:
        """Return bounded suggestions; short-circuit queries shorter than 2 chars."""
        cleaned = query.strip()
        if len(cleaned) < 2:
            return SearchSuggestionsResponse(developers=[], technologies=[], projects=[])

        devs = await self._devs.search(query=cleaned, viewer_id=viewer_id, limit=limit)
        techs = await self._tech.search(query=cleaned, limit=limit)
        proj_rows = await self._repo.search_projects_cursor(
            query=cleaned,
            technology=None,
            username=None,
            date_from=None,
            date_to=None,
            viewer_id=viewer_id,
            limit=limit,
        )
        projects = [
            ProjectSuggestionItem(
                id=p.id,
                title=p.project_details.title,
                author_username=p.author.username,
            )
            for p in proj_rows[:limit]
            if p.project_details is not None
        ]
        return SearchSuggestionsResponse(
            developers=devs.items,
            technologies=techs.items,
            projects=projects,
        )


class SearchHistoryService:
    """Service for private authenticated user search history."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        history_repo: SearchHistoryRepository,
    ) -> None:
        self._db = db_session
        self._repo = history_repo

    async def record_search(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        search_type: SearchType,
    ) -> SearchHistory:
        """Record a search query for the authenticated user."""
        entry = await self._repo.add_entry(
            user_id=user_id,
            query=query,
            search_type=search_type,
        )
        await self._db.commit()
        await self._db.refresh(entry)
        return entry

    async def list_history(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 20,
        cursor: str | None = None,
    ) -> SearchHistoryListResponse:
        """List the authenticated user's private search history."""
        c_ts, c_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
        rows = await self._repo.list_cursor(
            user_id=user_id,
            limit=limit,
            cursor_created_at=c_ts,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_chrono_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        return SearchHistoryListResponse(
            items=page,  # type: ignore[arg-type]
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def clear_history(self, *, user_id: uuid.UUID) -> int:
        """Clear all search history entries for the authenticated user."""
        deleted = await self._repo.clear_for_user(user_id)
        await self._db.commit()
        return deleted
