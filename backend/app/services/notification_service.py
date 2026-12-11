"""Notification service with in-transaction event creation and Redis unread cache."""

import base64
from datetime import datetime, timezone
import logging
import re
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.models.notification import Notification, NotificationType
from app.models.post import Post
from app.models.user import User
from app.repositories.notification_repository import NotificationRepository
from app.repositories.social_repository import BlockRepository, FollowRepository
from app.repositories.user_repository import UserRepository
from app.schemas.notification import (
    NotificationActorSummary,
    NotificationListResponse,
    NotificationResponse,
)
from app.services.access import ensure_can_access_post

logger = logging.getLogger(__name__)

_MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_]{3,32})\b")
_UNREAD_CACHE_PREFIX = "cache:notif:unread:"
_UNREAD_CACHE_TTL_SECONDS = 300


def extract_mentions(text: str | None) -> list[str]:
    """Extract unique normalized @username mentions from text."""
    if not text:
        return []
    seen: set[str] = set()
    ordered: list[str] = []
    for match in _MENTION_RE.findall(text):
        norm = match.lower()
        if norm not in seen:
            seen.add(norm)
            ordered.append(norm)
    return ordered


def _encode_cursor(created_at: datetime, record_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts, rid = decoded.split("|", 1)
        return datetime.fromisoformat(ts), uuid.UUID(rid)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _to_notification_response(n: Notification) -> NotificationResponse:
    actor_summary: NotificationActorSummary | None = None
    if n.actor is not None:
        profile = n.actor.profile
        actor_summary = NotificationActorSummary(
            id=n.actor.id,
            username=n.actor.username,
            full_name=profile.full_name if profile else None,
            avatar_url=profile.avatar_url if profile else None,
        )
    return NotificationResponse(
        notification_id=n.id,
        notification_type=n.notification_type,
        actor=actor_summary,
        entity_type=n.entity_type,
        entity_id=n.entity_id,
        message=n.message,
        is_read=n.is_read,
        read_at=n.read_at,
        created_at=n.created_at,
    )


class NotificationService:
    """Manages in-app notifications, event creation, and unread count caching."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        notification_repo: NotificationRepository | None = None,
        user_repo: UserRepository | None = None,
        follow_repo: FollowRepository | None = None,
        block_repo: BlockRepository | None = None,
        redis_client: Redis | None = None,
    ) -> None:
        self._db = db_session
        self._notifications = notification_repo or NotificationRepository(db_session)
        self._users = user_repo or UserRepository(db_session)
        self._follows = follow_repo or FollowRepository(db_session)
        self._blocks = block_repo or BlockRepository(db_session)
        self._redis = redis_client

    async def invalidate_unread_cache(self, recipient_ids: set[uuid.UUID] | list[uuid.UUID]) -> None:
        """Best-effort invalidation of cached unread counts after DB commit."""
        if self._redis is None or not recipient_ids:
            return
        for uid in recipient_ids:
            try:
                await self._redis.delete(f"{_UNREAD_CACHE_PREFIX}{uid}")
            except RedisError as exc:
                logger.warning("Failed to invalidate unread cache: %s", type(exc).__name__)

    async def _create_if_allowed(
        self,
        *,
        recipient_id: uuid.UUID,
        actor_id: uuid.UUID,
        notification_type: NotificationType,
        entity_type: str | None,
        entity_id: uuid.UUID | None,
        message: str,
        deduplicate: bool = True,
    ) -> uuid.UUID | None:
        if recipient_id == actor_id:
            return None
        if await self._blocks.is_blocked_either_way(recipient_id, actor_id):
            return None
        created = await self._notifications.create_notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            notification_type=notification_type,
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
            deduplicate=deduplicate,
        )
        return recipient_id if created is not None else None

    async def notify_follow(self, *, actor: User, recipient_id: uuid.UUID, follow_id: uuid.UUID) -> uuid.UUID | None:
        """Create FOLLOW notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=recipient_id,
            actor_id=actor.id,
            notification_type=NotificationType.FOLLOW,
            entity_type="follow",
            entity_id=follow_id,
            message=f"@{actor.username} started following you.",
        )

    async def notify_follow_request(
        self, *, actor: User, recipient_id: uuid.UUID, request_id: uuid.UUID
    ) -> uuid.UUID | None:
        """Create FOLLOW_REQUEST notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=recipient_id,
            actor_id=actor.id,
            notification_type=NotificationType.FOLLOW_REQUEST,
            entity_type="follow_request",
            entity_id=request_id,
            message=f"@{actor.username} requested to follow you.",
        )

    async def notify_follow_accepted(
        self, *, actor: User, recipient_id: uuid.UUID, follow_id: uuid.UUID
    ) -> uuid.UUID | None:
        """Create FOLLOW_ACCEPTED notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=recipient_id,
            actor_id=actor.id,
            notification_type=NotificationType.FOLLOW_ACCEPTED,
            entity_type="follow",
            entity_id=follow_id,
            message=f"@{actor.username} accepted your follow request.",
        )

    async def notify_post_like(
        self, *, actor: User, post_owner_id: uuid.UUID, post_id: uuid.UUID
    ) -> uuid.UUID | None:
        """Create POST_LIKE notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=post_owner_id,
            actor_id=actor.id,
            notification_type=NotificationType.POST_LIKE,
            entity_type="post",
            entity_id=post_id,
            message=f"@{actor.username} liked your post.",
        )

    async def notify_post_comment(
        self,
        *,
        actor: User,
        post_owner_id: uuid.UUID,
        post_id: uuid.UUID,
        comment_id: uuid.UUID,
    ) -> uuid.UUID | None:
        """Create POST_COMMENT notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=post_owner_id,
            actor_id=actor.id,
            notification_type=NotificationType.POST_COMMENT,
            entity_type="comment",
            entity_id=comment_id,
            message=f"@{actor.username} commented on your post.",
            deduplicate=False,
        )

    async def notify_comment_reply(
        self,
        *,
        actor: User,
        parent_author_id: uuid.UUID,
        comment_id: uuid.UUID,
    ) -> uuid.UUID | None:
        """Create COMMENT_REPLY notification inside the caller's transaction."""
        return await self._create_if_allowed(
            recipient_id=parent_author_id,
            actor_id=actor.id,
            notification_type=NotificationType.COMMENT_REPLY,
            entity_type="comment",
            entity_id=comment_id,
            message=f"@{actor.username} replied to your comment.",
            deduplicate=False,
        )

    async def notify_mentions(
        self,
        *,
        actor: User,
        text: str | None,
        post: Post,
        entity_type: str,
        entity_id: uuid.UUID,
    ) -> set[uuid.UUID]:
        """Detect @username mentions and notify accessible, non-blocked active users."""
        usernames = extract_mentions(text)
        if not usernames:
            return set()

        mentioned_users = await self._users.get_by_usernames(usernames)
        notified: set[uuid.UUID] = set()
        for target in mentioned_users:
            if target.id == actor.id:
                continue
            try:
                await ensure_can_access_post(
                    post=post,
                    viewer_id=target.id,
                    follow_repo=self._follows,
                    block_repo=self._blocks,
                    allow_draft_for_owner=False,
                )
            except (ForbiddenError, NotFoundError):
                continue

            uid = await self._create_if_allowed(
                recipient_id=target.id,
                actor_id=actor.id,
                notification_type=NotificationType.MENTION,
                entity_type=entity_type,
                entity_id=entity_id,
                message=f"@{actor.username} mentioned you.",
                deduplicate=True,
            )
            if uid is not None:
                notified.add(uid)
        return notified

    async def list_notifications(
        self,
        *,
        recipient_id: uuid.UUID,
        notification_type: NotificationType | None = None,
        is_read: bool | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> NotificationListResponse:
        """List notifications for recipient_id newest-first with cursor pagination."""
        c_ts, c_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._notifications.list_cursor(
            recipient_id=recipient_id,
            notification_type=notification_type,
            is_read=is_read,
            limit=limit,
            cursor_created_at=c_ts,
            cursor_id=c_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id)
            if has_more and page
            else None
        )
        return NotificationListResponse(
            items=[_to_notification_response(n) for n in page],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_unread_count(self, *, recipient_id: uuid.UUID) -> int:
        """Return unread count using Redis cache-aside with PostgreSQL as source of truth."""
        cache_key = f"{_UNREAD_CACHE_PREFIX}{recipient_id}"
        if self._redis is not None:
            try:
                cached = await self._redis.get(cache_key)
                if cached is not None:
                    return int(cached)
            except (RedisError, ValueError, TypeError) as exc:
                logger.warning("Unread count cache read failed: %s", type(exc).__name__)

        count = await self._notifications.unread_count(recipient_id)
        if self._redis is not None:
            try:
                await self._redis.set(cache_key, str(count), ex=_UNREAD_CACHE_TTL_SECONDS)
            except RedisError as exc:
                logger.warning("Unread count cache write failed: %s", type(exc).__name__)
        return count

    async def mark_as_read(
        self,
        *,
        recipient_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> NotificationResponse:
        """Mark a single notification as read after verifying recipient ownership."""
        notif = await self._notifications.get_by_id(notification_id)
        if notif is None:
            raise NotFoundError("Notification not found.")
        if notif.recipient_id != recipient_id:
            raise ForbiddenError("You do not have permission to modify this notification.")

        await self._notifications.mark_read(notif, datetime.now(timezone.utc))
        await self._db.commit()
        await self.invalidate_unread_cache({recipient_id})
        return _to_notification_response(notif)

    async def mark_all_as_read(self, *, recipient_id: uuid.UUID) -> int:
        """Mark all unread notifications for recipient_id as read."""
        updated = await self._notifications.mark_all_read(
            recipient_id, datetime.now(timezone.utc)
        )
        await self._db.commit()
        await self.invalidate_unread_cache({recipient_id})
        return updated

    async def delete_notification(
        self,
        *,
        recipient_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> None:
        """Delete a single notification after verifying recipient ownership."""
        notif = await self._notifications.get_by_id(notification_id)
        if notif is None:
            raise NotFoundError("Notification not found.")
        if notif.recipient_id != recipient_id:
            raise ForbiddenError("You do not have permission to delete this notification.")

        await self._notifications.delete_one(notif)
        await self._db.commit()
        await self.invalidate_unread_cache({recipient_id})

    async def clear_notifications(self, *, recipient_id: uuid.UUID) -> int:
        """Delete all notifications belonging to recipient_id."""
        deleted = await self._notifications.clear_all(recipient_id)
        await self._db.commit()
        await self.invalidate_unread_cache({recipient_id})
        return deleted
