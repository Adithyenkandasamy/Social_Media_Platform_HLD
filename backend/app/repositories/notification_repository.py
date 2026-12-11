"""Repository for Notification persistence and unread count aggregation."""

from datetime import datetime
import uuid

from sqlalchemy import and_, delete, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.notification import Notification, NotificationType
from app.models.social import Block
from app.models.user import User


def _actor_not_blocked_clause(recipient_id: uuid.UUID) -> object:
    """Exclude notifications from actors with a bidirectional block."""
    blocked = exists(
        select(Block.id).where(
            or_(
                and_(Block.blocker_id == recipient_id, Block.blocked_id == Notification.actor_id),
                and_(Block.blocker_id == Notification.actor_id, Block.blocked_id == recipient_id),
            )
        )
    )
    return or_(Notification.actor_id.is_(None), ~blocked)


class NotificationRepository:
    """Encapsulates async SQLAlchemy queries for Notification entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_notification(
        self,
        *,
        recipient_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        notification_type: NotificationType,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        message: str | None = None,
        deduplicate: bool = True,
    ) -> Notification | None:
        """Create and flush a notification, optionally skipping identical duplicates."""
        if deduplicate and actor_id is not None:
            dup_stmt = select(Notification.id).where(
                Notification.recipient_id == recipient_id,
                Notification.actor_id == actor_id,
                Notification.notification_type == notification_type,
                Notification.entity_type == entity_type,
                Notification.entity_id == entity_id,
            )
            existing = await self._session.execute(dup_stmt)
            if existing.scalar_one_or_none() is not None:
                return None

        notification = Notification(
            recipient_id=recipient_id,
            actor_id=actor_id,
            notification_type=notification_type,
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
        )
        self._session.add(notification)
        await self._session.flush()
        return notification

    async def get_by_id(self, notification_id: uuid.UUID) -> Notification | None:
        """Fetch a notification by ID with eager-loaded actor profile."""
        stmt = (
            select(Notification)
            .options(joinedload(Notification.actor).joinedload(User.profile))
            .where(Notification.id == notification_id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_cursor(
        self,
        *,
        recipient_id: uuid.UUID,
        notification_type: NotificationType | None = None,
        is_read: bool | None = None,
        limit: int = 20,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Notification]:
        """List notifications for recipient newest-first with cursor pagination."""
        stmt = (
            select(Notification)
            .options(joinedload(Notification.actor).joinedload(User.profile))
            .where(
                Notification.recipient_id == recipient_id,
                _actor_not_blocked_clause(recipient_id),
            )
        )
        if notification_type is not None:
            stmt = stmt.where(Notification.notification_type == notification_type)
        if is_read is not None:
            stmt = stmt.where(Notification.is_read.is_(is_read))

        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Notification.created_at < cursor_created_at,
                    and_(
                        Notification.created_at == cursor_created_at,
                        Notification.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            Notification.created_at.desc(), Notification.id.desc()
        ).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def unread_count(self, recipient_id: uuid.UUID) -> int:
        """Return unread notification count for recipient via SQL COUNT."""
        stmt = select(func.count(Notification.id)).where(
            Notification.recipient_id == recipient_id,
            Notification.is_read.is_(False),
            _actor_not_blocked_clause(recipient_id),
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    async def mark_read(
        self,
        notification: Notification,
        read_at: datetime,
    ) -> Notification:
        """Mark a single notification as read."""
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = read_at
            await self._session.flush()
        return notification

    async def mark_all_read(
        self,
        recipient_id: uuid.UUID,
        read_at: datetime,
    ) -> int:
        """Mark all unread notifications for recipient_id as read."""
        stmt = (
            update(Notification)
            .where(
                Notification.recipient_id == recipient_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=read_at)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

    async def delete_one(self, notification: Notification) -> None:
        """Delete a single notification."""
        await self._session.delete(notification)
        await self._session.flush()

    async def clear_all(self, recipient_id: uuid.UUID) -> int:
        """Delete all notifications belonging to recipient_id."""
        stmt = delete(Notification).where(Notification.recipient_id == recipient_id)
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
