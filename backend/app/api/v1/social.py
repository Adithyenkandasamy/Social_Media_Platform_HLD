"""Follow system, follow requests, and user blocking API routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    get_current_verified_user,
    get_optional_current_user,
)
from app.infrastructure.database import get_db_session
from app.models.user import User
from app.repositories.social_repository import BlockRepository, FollowRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import MessageResponse
from app.schemas.social import (
    BlockedUsersListResponse,
    BlockResponse,
    FollowRequestListResponse,
    FollowResponse,
    FollowStatusResponse,
    SocialUserListResponse,
)
from app.services.notification_service import NotificationService
from app.services.social_service import SocialService

users_social_router = APIRouter(prefix="/users", tags=["social"])
follow_requests_router = APIRouter(prefix="/follow-requests", tags=["social"])


def get_social_service(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
) -> SocialService:
    """Wire SocialService with repositories and notification service."""
    redis_client = getattr(request.app.state, "redis_client", None)
    return SocialService(
        db_session=db_session,
        user_repo=UserRepository(db_session),
        follow_repo=FollowRepository(db_session),
        block_repo=BlockRepository(db_session),
        notification_service=NotificationService(
            db_session=db_session,
            redis_client=redis_client,
        ),
    )


@users_social_router.get("/me/blocks", response_model=BlockedUsersListResponse)
async def list_blocked_users(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> BlockedUsersListResponse:
    """List users blocked by the authenticated user."""
    return await social_service.list_blocked_users(
        current_user=current_user,
        limit=limit,
        cursor=cursor,
    )


@users_social_router.post(
    "/{username}/follow",
    response_model=FollowResponse,
    status_code=status.HTTP_201_CREATED,
)
async def follow_user(
    username: str,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> FollowResponse:
    """Follow a public user or send a follow request to a private user."""
    follow = await social_service.follow_user(
        current_user=current_user,
        target_username=username,
    )
    return FollowResponse.model_validate(follow)


@users_social_router.delete("/{username}/follow", response_model=MessageResponse)
async def unfollow_user(
    username: str,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> MessageResponse:
    """Unfollow a user or cancel a pending follow request."""
    await social_service.unfollow_user(
        current_user=current_user,
        target_username=username,
    )
    return MessageResponse(message="Unfollowed successfully.")


@users_social_router.get("/{username}/followers", response_model=SocialUserListResponse)
async def list_followers(
    username: str,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    social_service: SocialService = Depends(get_social_service),
) -> SocialUserListResponse:
    """List accepted followers for a user respecting privacy and blocks."""
    return await social_service.list_followers(
        target_username=username,
        viewer=viewer,
        limit=limit,
        cursor=cursor,
    )


@users_social_router.get("/{username}/following", response_model=SocialUserListResponse)
async def list_following(
    username: str,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    social_service: SocialService = Depends(get_social_service),
) -> SocialUserListResponse:
    """List accepted accounts followed by a user respecting privacy and blocks."""
    return await social_service.list_following(
        target_username=username,
        viewer=viewer,
        limit=limit,
        cursor=cursor,
    )


@users_social_router.get("/{username}/follow-status", response_model=FollowStatusResponse)
async def get_follow_status(
    username: str,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> FollowStatusResponse:
    """Retrieve bidirectional follow and block status with a target user."""
    return await social_service.get_follow_status(
        current_user=current_user,
        target_username=username,
    )


@users_social_router.post(
    "/{username}/block",
    response_model=BlockResponse,
    status_code=status.HTTP_201_CREATED,
)
async def block_user(
    username: str,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> BlockResponse:
    """Block a user and remove any existing follow relationships or requests."""
    block = await social_service.block_user(
        current_user=current_user,
        target_username=username,
    )
    return BlockResponse.model_validate(block)


@users_social_router.delete("/{username}/block", response_model=MessageResponse)
async def unblock_user(
    username: str,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> MessageResponse:
    """Unblock a user without restoring previous follow relationships."""
    await social_service.unblock_user(
        current_user=current_user,
        target_username=username,
    )
    return MessageResponse(message="User unblocked successfully.")


@follow_requests_router.get("", response_model=FollowRequestListResponse)
async def list_follow_requests(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> FollowRequestListResponse:
    """List incoming pending follow requests for the authenticated user."""
    return await social_service.list_follow_requests(
        current_user=current_user,
        limit=limit,
        cursor=cursor,
    )


@follow_requests_router.post("/{request_id}/accept", response_model=FollowResponse)
async def accept_follow_request(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> FollowResponse:
    """Accept an incoming pending follow request."""
    follow = await social_service.accept_follow_request(
        current_user=current_user,
        request_id=request_id,
    )
    return FollowResponse.model_validate(follow)


@follow_requests_router.post("/{request_id}/reject", response_model=MessageResponse)
async def reject_follow_request(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    social_service: SocialService = Depends(get_social_service),
) -> MessageResponse:
    """Reject and remove an incoming pending follow request."""
    await social_service.reject_follow_request(
        current_user=current_user,
        request_id=request_id,
    )
    return MessageResponse(message="Follow request rejected.")
