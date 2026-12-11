"""Repositories for PostLike and Comment persistence operations."""

from datetime import datetime
import uuid

from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload

from app.core.exceptions import ConflictError
from app.models.interaction import Comment, PostLike
from app.models.user import User


class PostLikeRepository:
    """Encapsulates async SQLAlchemy queries for PostLike."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_like(
        self,
        user_id: uuid.UUID,
        post_id: uuid.UUID,
    ) -> PostLike | None:
        """Fetch a PostLike record if it exists."""
        stmt = select(PostLike).where(
            PostLike.user_id == user_id,
            PostLike.post_id == post_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_like(
        self,
        *,
        user_id: uuid.UUID,
        post_id: uuid.UUID,
    ) -> PostLike:
        """Persist a PostLike, translating duplicate key violations to ConflictError."""
        like = PostLike(user_id=user_id, post_id=post_id)
        self._session.add(like)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("Post is already liked.") from exc
        return like

    async def delete_like(
        self,
        *,
        user_id: uuid.UUID,
        post_id: uuid.UUID,
    ) -> bool:
        """Delete a PostLike record; return True if removed."""
        stmt = delete(PostLike).where(
            PostLike.user_id == user_id,
            PostLike.post_id == post_id,
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0) == 1

    async def list_likes_cursor(
        self,
        post_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[PostLike]:
        """List users who liked a post using keyset cursor pagination."""
        stmt = (
            select(PostLike)
            .options(joinedload(PostLike.user).joinedload(User.profile))
            .where(PostLike.post_id == post_id)
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    PostLike.created_at < cursor_created_at,
                    and_(PostLike.created_at == cursor_created_at, PostLike.id < cursor_id),
                )
            )
        stmt = stmt.order_by(PostLike.created_at.desc(), PostLike.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count_for_posts(
        self,
        post_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        """Batch-aggregate like counts for a list of post IDs."""
        if not post_ids:
            return {}
        stmt = (
            select(PostLike.post_id, func.count(PostLike.id))
            .where(PostLike.post_id.in_(post_ids))
            .group_by(PostLike.post_id)
        )
        result = await self._session.execute(stmt)
        return {row[0]: int(row[1]) for row in result.all()}

    async def get_liked_post_ids(
        self,
        post_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> set[uuid.UUID]:
        """Return the subset of post_ids liked by user_id."""
        if not post_ids:
            return set()
        stmt = select(PostLike.post_id).where(
            PostLike.user_id == user_id,
            PostLike.post_id.in_(post_ids),
        )
        result = await self._session.execute(stmt)
        return {row[0] for row in result.all()}


class CommentRepository:
    """Encapsulates async SQLAlchemy queries for Comment and reply threads."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(
        self,
        comment_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Comment | None:
        """Fetch a comment by ID with eager-loaded author and post."""
        stmt = (
            select(Comment)
            .options(
                joinedload(Comment.author).joinedload(User.profile),
                joinedload(Comment.post),
            )
            .where(Comment.id == comment_id)
        )
        if not include_deleted:
            stmt = stmt.where(Comment.deleted_at.is_(None))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_comment(
        self,
        *,
        post_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
        parent_id: uuid.UUID | None = None,
    ) -> Comment:
        """Create and flush a Comment or reply."""
        comment = Comment(
            post_id=post_id,
            user_id=user_id,
            content=content,
            parent_id=parent_id,
        )
        self._session.add(comment)
        await self._session.flush()
        return comment

    async def soft_delete_comment(
        self,
        comment: Comment,
        deleted_at: datetime,
    ) -> None:
        """Soft-delete a comment."""
        comment.deleted_at = deleted_at
        await self._session.flush()

    async def list_top_level_cursor(
        self,
        post_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Comment]:
        """List top-level comments, keeping deleted parents only if they have active replies."""
        reply_alias = aliased(Comment)
        has_active_reply = exists(
            select(reply_alias.id).where(
                reply_alias.parent_id == Comment.id,
                reply_alias.deleted_at.is_(None),
            )
        )

        stmt = (
            select(Comment)
            .options(joinedload(Comment.author).joinedload(User.profile))
            .where(
                Comment.post_id == post_id,
                Comment.parent_id.is_(None),
                or_(Comment.deleted_at.is_(None), has_active_reply),
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Comment.created_at < cursor_created_at,
                    and_(Comment.created_at == cursor_created_at, Comment.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Comment.created_at.desc(), Comment.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_replies_for_parents(
        self,
        parent_ids: list[uuid.UUID],
    ) -> list[Comment]:
        """Batch-fetch non-deleted replies for a list of top-level comment IDs."""
        if not parent_ids:
            return []
        stmt = (
            select(Comment)
            .options(joinedload(Comment.author).joinedload(User.profile))
            .where(
                Comment.parent_id.in_(parent_ids),
                Comment.deleted_at.is_(None),
            )
            .order_by(Comment.created_at.asc(), Comment.id.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count_for_posts(
        self,
        post_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, int]:
        """Batch-aggregate non-deleted comment counts for a list of post IDs."""
        if not post_ids:
            return {}
        stmt = (
            select(Comment.post_id, func.count(Comment.id))
            .where(
                Comment.post_id.in_(post_ids),
                Comment.deleted_at.is_(None),
            )
            .group_by(Comment.post_id)
        )
        result = await self._session.execute(stmt)
        return {row[0]: int(row[1]) for row in result.all()}
