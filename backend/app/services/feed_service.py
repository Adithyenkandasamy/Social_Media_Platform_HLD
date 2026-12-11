"""Business logic service for personalized, chronological, and project feeds."""

import base64
from datetime import datetime, timezone
import uuid

from app.core.exceptions import BadRequestError
from app.infrastructure.storage import StorageProvider
from app.models.post import Post
from app.repositories.feed_repository import FeedRepository
from app.repositories.interaction_repository import (
    CommentRepository,
    PostLikeRepository,
)
from app.schemas.post import (
    PostAuthorPublic,
    PostListResponse,
    PostMediaResponse,
    PostResponse,
    ProjectDetailsResponse,
    ProjectTechnologyResponse,
)
from app.services.feed_ranking import FeedRankingWeights


def _encode_chrono_cursor(created_at: datetime, post_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{post_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_chrono_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, id_str = decoded.split("|", 1)
        return datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _encode_ranked_cursor(score: int, created_at: datetime, post_id: uuid.UUID) -> str:
    raw = f"{score}|{created_at.isoformat()}|{post_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_ranked_cursor(cursor: str) -> tuple[int, datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        score_str, ts_str, id_str = decoded.split("|", 2)
        return int(score_str), datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


class FeedService:
    """Orchestrates Following, For You, Latest, and Project feeds."""

    def __init__(
        self,
        *,
        feed_repo: FeedRepository,
        like_repo: PostLikeRepository,
        comment_repo: CommentRepository,
        storage: StorageProvider,
        ranking_weights: FeedRankingWeights | None = None,
    ) -> None:
        self._feed = feed_repo
        self._likes = like_repo
        self._comments = comment_repo
        self._storage = storage
        self._weights = ranking_weights or FeedRankingWeights()

    async def _serialize_posts(
        self,
        posts: list[Post],
        *,
        viewer_id: uuid.UUID | None,
    ) -> list[PostResponse]:
        if not posts:
            return []

        post_ids = [p.id for p in posts]
        like_counts = await self._likes.count_for_posts(post_ids)
        comment_counts = await self._comments.count_for_posts(post_ids)
        liked_ids = (
            await self._likes.get_liked_post_ids(post_ids, viewer_id)
            if viewer_id is not None
            else set()
        )

        items: list[PostResponse] = []
        for post in posts:
            profile = post.author.profile
            author = PostAuthorPublic(
                id=post.author.id,
                username=post.author.username,
                full_name=profile.full_name if profile else None,
                avatar_url=profile.avatar_url if profile else None,
            )

            media_items: list[PostMediaResponse] = []
            for m in sorted(post.media_items, key=lambda x: x.position):
                media_items.append(
                    PostMediaResponse(
                        id=m.id,
                        url=await self._storage.generate_url(key=m.storage_key),
                        media_type=m.media_type,
                        mime_type=m.mime_type,
                        file_size=m.file_size,
                        width=m.width,
                        height=m.height,
                        position=m.position,
                        alt_text=m.alt_text,
                        created_at=m.created_at,
                    )
                )

            project_resp: ProjectDetailsResponse | None = None
            if post.project_details is not None:
                pd = post.project_details
                project_resp = ProjectDetailsResponse(
                    id=pd.id,
                    title=pd.title,
                    description=pd.description,
                    github_url=pd.github_url,
                    live_demo_url=pd.live_demo_url,
                    thumbnail_url=pd.thumbnail_url,
                    technologies=[
                        ProjectTechnologyResponse(
                            id=ps.skill.id,
                            name=ps.skill.name,
                            normalized_name=ps.skill.normalized_name,
                        )
                        for ps in pd.technologies
                    ],
                )

            items.append(
                PostResponse(
                    id=post.id,
                    post_type=post.post_type,
                    content=post.content,
                    status=post.status,
                    created_at=post.created_at,
                    updated_at=post.updated_at,
                    author=author,
                    media=media_items,
                    project_details=project_resp,
                    like_count=like_counts.get(post.id, 0),
                    comment_count=comment_counts.get(post.id, 0),
                    is_liked=post.id in liked_ids,
                )
            )
        return items

    async def get_following_feed(
        self,
        *,
        viewer_id: uuid.UUID,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Return chronological posts from accepted follows and the viewer's own posts."""
        cursor_ts, cursor_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
        rows = await self._feed.list_following_cursor(
            viewer_id=viewer_id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_chrono_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        items = await self._serialize_posts(page, viewer_id=viewer_id)
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get_latest_feed(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Return recent accessible published posts sorted chronologically."""
        cursor_ts, cursor_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
        rows = await self._feed.list_latest_cursor(
            viewer_id=viewer_id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_chrono_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        items = await self._serialize_posts(page, viewer_id=viewer_id)
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get_projects_feed(
        self,
        *,
        viewer_id: uuid.UUID | None,
        skill: str | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Return published project showcase posts, optionally filtered by skill."""
        skill_normalized = skill.strip().lower() if skill and skill.strip() else None
        cursor_ts, cursor_id = _decode_chrono_cursor(cursor) if cursor else (None, None)
        rows = await self._feed.list_projects_cursor(
            viewer_id=viewer_id,
            skill_normalized=skill_normalized,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_chrono_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        items = await self._serialize_posts(page, viewer_id=viewer_id)
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get_for_you_feed(
        self,
        *,
        viewer_id: uuid.UUID,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostListResponse:
        """Return ranked discovery posts outside the viewer's following list."""
        cursor_score, cursor_ts, cursor_id = (
            _decode_ranked_cursor(cursor) if cursor else (None, None, None)
        )
        now = datetime.now(timezone.utc)
        rows = await self._feed.list_for_you_cursor(
            viewer_id=viewer_id,
            now=now,
            weights=self._weights,
            limit=limit,
            cursor_score=cursor_score,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_ranked_cursor(page[-1][1], page[-1][0].created_at, page[-1][0].id)
            if has_more and page
            else None
        )
        items = await self._serialize_posts([row[0] for row in page], viewer_id=viewer_id)
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)
