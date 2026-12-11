"""Business logic service for post likes and comments."""

import base64
from collections import defaultdict
from datetime import datetime, timezone
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.models.interaction import Comment
from app.models.user import User
from app.repositories.interaction_repository import (
    CommentRepository,
    PostLikeRepository,
)
from app.repositories.post_repository import PostRepository
from app.repositories.social_repository import BlockRepository, FollowRepository
from app.schemas.interaction import (
    CommentAuthorPublic,
    CommentListResponse,
    CommentReplyResponse,
    CommentResponse,
    LikeStatusResponse,
    PostLikesListResponse,
)
from app.schemas.social import SocialUserSummary
from app.services.access import ensure_can_access_post
from app.services.notification_service import NotificationService


def _encode_cursor(created_at: datetime, record_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, id_str = decoded.split("|", 1)
        return datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _to_comment_author(user: User) -> CommentAuthorPublic:
    profile = user.profile
    return CommentAuthorPublic(
        id=user.id,
        username=user.username,
        full_name=profile.full_name if profile else None,
        avatar_url=profile.avatar_url if profile else None,
    )


def _to_social_summary(user: User) -> SocialUserSummary:
    profile = user.profile
    return SocialUserSummary(
        id=user.id,
        username=user.username,
        full_name=profile.full_name if profile else None,
        headline=profile.headline if profile else None,
        avatar_url=profile.avatar_url if profile else None,
    )


class InteractionService:
    """Orchestrates post likes and comments with privacy and block enforcement."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        post_repo: PostRepository,
        like_repo: PostLikeRepository,
        comment_repo: CommentRepository,
        follow_repo: FollowRepository,
        block_repo: BlockRepository,
        notification_service: NotificationService | None = None,
    ) -> None:
        self._db = db_session
        self._posts = post_repo
        self._likes = like_repo
        self._comments = comment_repo
        self._follows = follow_repo
        self._blocks = block_repo
        self._notifications = notification_service or NotificationService(
            db_session=db_session,
            follow_repo=follow_repo,
            block_repo=block_repo,
        )

    async def like_post(
        self,
        *,
        current_user: User,
        post_id: uuid.UUID,
    ) -> LikeStatusResponse:
        """Like a post after verifying post availability, privacy, and block rules."""
        post = await self._posts.get_by_id(post_id)
        await ensure_can_access_post(
            post=post,
            viewer_id=current_user.id,
            follow_repo=self._follows,
            block_repo=self._blocks,
            allow_draft_for_owner=False,
        )

        await self._likes.create_like(user_id=current_user.id, post_id=post_id)
        notified = await self._notifications.notify_post_like(
            actor=current_user,
            post_owner_id=post.user_id,
            post_id=post_id,
        )
        await self._db.commit()
        if notified is not None:
            await self._notifications.invalidate_unread_cache({notified})

        counts = await self._likes.count_for_posts([post_id])
        return LikeStatusResponse(
            post_id=post_id,
            liked=True,
            like_count=counts.get(post_id, 0),
        )

    async def unlike_post(
        self,
        *,
        current_user: User,
        post_id: uuid.UUID,
    ) -> LikeStatusResponse:
        """Remove the user's like gracefully (idempotent if already removed)."""
        post = await self._posts.get_by_id(post_id)
        await ensure_can_access_post(
            post=post,
            viewer_id=current_user.id,
            follow_repo=self._follows,
            block_repo=self._blocks,
            allow_draft_for_owner=False,
        )

        removed = await self._likes.delete_like(user_id=current_user.id, post_id=post_id)
        if removed:
            await self._db.commit()

        counts = await self._likes.count_for_posts([post_id])
        return LikeStatusResponse(
            post_id=post_id,
            liked=False,
            like_count=counts.get(post_id, 0),
        )

    async def list_post_likes(
        self,
        *,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> PostLikesListResponse:
        """List users who liked a post using cursor pagination."""
        post = await self._posts.get_by_id(post_id)
        await ensure_can_access_post(
            post=post,
            viewer_id=viewer_id,
            follow_repo=self._follows,
            block_repo=self._blocks,
            allow_draft_for_owner=False,
        )

        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._likes.list_likes_cursor(
            post_id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )
        items = [_to_social_summary(row.user) for row in page]
        return PostLikesListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def create_comment(
        self,
        *,
        current_user: User,
        post_id: uuid.UUID,
        content: str,
        parent_id: uuid.UUID | None = None,
    ) -> CommentResponse:
        """Create a top-level comment or single-level reply on an accessible post."""
        post = await self._posts.get_by_id(post_id)
        await ensure_can_access_post(
            post=post,
            viewer_id=current_user.id,
            follow_repo=self._follows,
            block_repo=self._blocks,
            allow_draft_for_owner=False,
        )

        parent: Comment | None = None
        if parent_id is not None:
            parent = await self._comments.get_by_id(parent_id, include_deleted=False)
            if parent is None:
                raise NotFoundError("Parent comment not found.")
            if parent.post_id != post_id:
                raise BadRequestError("Parent comment does not belong to this post.")
            if parent.parent_id is not None:
                raise BadRequestError("Replies to replies are not allowed.")

        comment = await self._comments.create_comment(
            post_id=post_id,
            user_id=current_user.id,
            content=content,
            parent_id=parent_id,
        )
        to_invalidate: set[uuid.UUID] = set()
        if parent is not None:
            reply_uid = await self._notifications.notify_comment_reply(
                actor=current_user,
                parent_author_id=parent.user_id,
                comment_id=comment.id,
            )
            if reply_uid is not None:
                to_invalidate.add(reply_uid)
        else:
            comment_uid = await self._notifications.notify_post_comment(
                actor=current_user,
                post_owner_id=post.user_id,
                post_id=post_id,
                comment_id=comment.id,
            )
            if comment_uid is not None:
                to_invalidate.add(comment_uid)

        mention_uids = await self._notifications.notify_mentions(
            actor=current_user,
            text=content,
            post=post,
            entity_type="comment",
            entity_id=comment.id,
        )
        to_invalidate.update(mention_uids)

        await self._db.commit()
        await self._notifications.invalidate_unread_cache(to_invalidate)

        loaded = await self._comments.get_by_id(comment.id)
        assert loaded is not None
        return CommentResponse(
            id=loaded.id,
            post_id=loaded.post_id,
            parent_id=loaded.parent_id,
            content=loaded.content,
            is_deleted=False,
            author=_to_comment_author(loaded.author),
            replies=[],
            created_at=loaded.created_at,
            updated_at=loaded.updated_at,
        )

    async def list_post_comments(
        self,
        *,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        cursor: str | None = None,
        max_replies_per_comment: int = 20,
    ) -> CommentListResponse:
        """List top-level comments with bounded single-level replies without N+1 queries."""
        post = await self._posts.get_by_id(post_id)
        await ensure_can_access_post(
            post=post,
            viewer_id=viewer_id,
            follow_repo=self._follows,
            block_repo=self._blocks,
            allow_draft_for_owner=False,
        )

        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._comments.list_top_level_cursor(
            post_id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )

        parent_ids = [c.id for c in page]
        all_replies = await self._comments.list_replies_for_parents(parent_ids)
        replies_by_parent: dict[uuid.UUID, list[Comment]] = defaultdict(list)
        for reply in all_replies:
            if reply.parent_id is not None and len(replies_by_parent[reply.parent_id]) < max_replies_per_comment:
                replies_by_parent[reply.parent_id].append(reply)

        items: list[CommentResponse] = []
        for comment in page:
            is_deleted = comment.deleted_at is not None
            reply_items = [
                CommentReplyResponse(
                    id=r.id,
                    post_id=r.post_id,
                    parent_id=r.parent_id,  # type: ignore[arg-type]
                    content=r.content,
                    author=_to_comment_author(r.author),
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
                for r in replies_by_parent.get(comment.id, [])
            ]
            items.append(
                CommentResponse(
                    id=comment.id,
                    post_id=comment.post_id,
                    parent_id=comment.parent_id,
                    content="[deleted]" if is_deleted else comment.content,
                    is_deleted=is_deleted,
                    author=None if is_deleted else _to_comment_author(comment.author),
                    replies=reply_items,
                    created_at=comment.created_at,
                    updated_at=comment.updated_at,
                )
            )

        return CommentListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def update_comment(
        self,
        *,
        current_user: User,
        comment_id: uuid.UUID,
        content: str,
    ) -> CommentResponse:
        """Edit an existing comment owned by current_user."""
        comment = await self._comments.get_by_id(comment_id, include_deleted=False)
        if comment is None:
            raise NotFoundError("Comment not found.")
        if comment.user_id != current_user.id:
            raise ForbiddenError("You do not have permission to edit this comment.")

        comment.content = content
        comment.updated_at = datetime.now(timezone.utc)
        await self._db.commit()

        loaded = await self._comments.get_by_id(comment.id)
        assert loaded is not None
        return CommentResponse(
            id=loaded.id,
            post_id=loaded.post_id,
            parent_id=loaded.parent_id,
            content=loaded.content,
            is_deleted=False,
            author=_to_comment_author(loaded.author),
            replies=[],
            created_at=loaded.created_at,
            updated_at=loaded.updated_at,
        )

    async def delete_comment(
        self,
        *,
        current_user: User,
        comment_id: uuid.UUID,
    ) -> None:
        """Soft-delete a comment owned by current_user while preserving thread integrity."""
        comment = await self._comments.get_by_id(comment_id, include_deleted=False)
        if comment is None:
            raise NotFoundError("Comment not found.")
        if comment.user_id != current_user.id:
            raise ForbiddenError("You do not have permission to delete this comment.")

        await self._comments.soft_delete_comment(comment, datetime.now(timezone.utc))
        await self._db.commit()
