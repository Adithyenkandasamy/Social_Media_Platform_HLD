"""Pydantic v2 schemas for in-app notifications."""

from datetime import datetime
import uuid

from pydantic import BaseModel

from app.models.notification import NotificationType


class NotificationActorSummary(BaseModel):
    """Public profile summary of the user who triggered the notification."""

    id: uuid.UUID
    username: str
    full_name: str | None = None
    avatar_url: str | None = None


class NotificationResponse(BaseModel):
    """Serialized notification item."""

    notification_id: uuid.UUID
    notification_type: NotificationType
    actor: NotificationActorSummary | None = None
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    message: str | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    """Cursor-paginated list of notifications."""

    items: list[NotificationResponse]
    next_cursor: str | None = None
    has_more: bool


class UnreadCountResponse(BaseModel):
    """Unread notification count response."""

    unread_count: int
