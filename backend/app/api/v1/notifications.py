"""In-app notification API routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_verified_user
from app.infrastructure.database import get_db_session
from app.models.notification import NotificationType
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    UnreadCountResponse,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


def get_notification_service(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
) -> NotificationService:
    """Wire NotificationService with DB session and optional Redis unread cache."""
    redis_client = getattr(request.app.state, "redis_client", None)
    return NotificationService(
        db_session=db_session,
        redis_client=redis_client,
    )


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    notification_type: NotificationType | None = Query(default=None),
    is_read: bool | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationListResponse:
    """List notifications for the authenticated user newest-first."""
    return await service.list_notifications(
        recipient_id=current_user.id,
        notification_type=notification_type,
        is_read=is_read,
        limit=limit,
        cursor=cursor,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def get_unread_count(
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> UnreadCountResponse:
    """Return unread notification count for the authenticated user."""
    count = await service.get_unread_count(recipient_id=current_user.id)
    return UnreadCountResponse(unread_count=count)


@router.patch("/read-all", response_model=MessageResponse)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> MessageResponse:
    """Mark all unread notifications for the authenticated user as read."""
    await service.mark_all_as_read(recipient_id=current_user.id)
    return MessageResponse(message="All notifications marked as read.")


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationResponse:
    """Mark a single notification as read."""
    return await service.mark_as_read(
        recipient_id=current_user.id,
        notification_id=notification_id,
    )


@router.delete("/{notification_id}", response_model=MessageResponse)
async def delete_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> MessageResponse:
    """Delete a single notification owned by the authenticated user."""
    await service.delete_notification(
        recipient_id=current_user.id,
        notification_id=notification_id,
    )
    return MessageResponse(message="Notification deleted.")


@router.delete("", response_model=MessageResponse)
async def clear_notifications(
    current_user: User = Depends(get_current_verified_user),
    service: NotificationService = Depends(get_notification_service),
) -> MessageResponse:
    """Clear all notifications belonging to the authenticated user."""
    await service.clear_notifications(recipient_id=current_user.id)
    return MessageResponse(message="Notifications cleared.")
