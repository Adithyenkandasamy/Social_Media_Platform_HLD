"""Deterministic Explore discovery service for developers, posts, and projects."""

from datetime import datetime, timezone
import uuid

from app.models.post import PostType
from app.repositories.explore_repository import ExploreRepository
from app.schemas.post import PostListResponse
from app.schemas.search import DeveloperSearchListResponse
from app.services.feed_service import FeedService
from app.services.search_service import (
    _decode_scored_cursor,
    _encode_scored_cursor,
    _to_user_summary,
)


class ExploreService:
    """Orchestrates deterministic discovery across developers, posts, and projects."""

    def __init__(
        self,
        *,
        explore_repo: ExploreRepository,
        feed_service: FeedService,
    ) -> None:
        self._repo = explore_repo
        self._serializer = feed_service

    async def explore_developers(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> DeveloperSearchListResponse:
        """Discover active public developers ranked by activity, followers, and skills."""
        c_score, c_ts, c_id = (
            _decode_scored_cursor(cursor) if cursor else (None, None, None)
        )
        rows = await self._repo.explore_developers_cursor(
            viewer_id=viewer_id,
            now=datetime.now(timezone.utc),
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

    async def explore_posts(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Discover accessible published posts ranked by engagement and recency."""
        c_score, c_ts, c_id = (
            _decode_scored_cursor(cursor) if cursor else (None, None, None)
        )
        rows = await self._repo.explore_posts_cursor(
            viewer_id=viewer_id,
            now=datetime.now(timezone.utc),
            post_type=None,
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
        items = await self._serializer._serialize_posts(  # noqa: SLF001
            [p for p, _ in page], viewer_id=viewer_id
        )
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def explore_projects(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Discover accessible published project showcases ranked deterministically."""
        c_score, c_ts, c_id = (
            _decode_scored_cursor(cursor) if cursor else (None, None, None)
        )
        rows = await self._repo.explore_posts_cursor(
            viewer_id=viewer_id,
            now=datetime.now(timezone.utc),
            post_type=PostType.PROJECT,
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
        items = await self._serializer._serialize_posts(  # noqa: SLF001
            [p for p, _ in page], viewer_id=viewer_id
        )
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)
