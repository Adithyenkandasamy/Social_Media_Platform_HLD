"""Likes and comments API routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    get_current_verified_user,
    get_optional_current_user,
)
from app.infrastructure.database import get_db_session
from app.models.user import User
from app.repositories.interaction_repository import (
    CommentRepository,
    PostLikeRepository,
)
from app.repositories.post_repository import PostRepository
from app.repositories.social_repository import BlockRepository, FollowRepository
from app.schemas.auth import MessageResponse
from app.schemas.interaction import (
    CommentCreateRequest,
    CommentListResponse,
    CommentResponse,
    CommentUpdateRequest,
    LikeStatusResponse,
    PostLikesListResponse,
)
from app.services.interaction_service import InteractionService
from app.services.notification_service import NotificationService

post_interactions_router = APIRouter(prefix="/posts", tags=["interactions"])
comments_router = APIRouter(prefix="/comments", tags=["interactions"])


def get_interaction_service(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
) -> InteractionService:
    """Wire InteractionService with repositories and notification service."""
    redis_client = getattr(request.app.state, "redis_client", None)
    return InteractionService(
        db_session=db_session,
        post_repo=PostRepository(db_session),
        like_repo=PostLikeRepository(db_session),
        comment_repo=CommentRepository(db_session),
        follow_repo=FollowRepository(db_session),
        block_repo=BlockRepository(db_session),
        notification_service=NotificationService(
            db_session=db_session,
            redis_client=redis_client,
        ),
    )


@post_interactions_router.post(
    "/{post_id}/like",
    response_model=LikeStatusResponse,
    status_code=status.HTTP_201_CREATED,
)
async def like_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> LikeStatusResponse:
    """Like a post."""
    return await interaction_service.like_post(
        current_user=current_user,
        post_id=post_id,
    )


@post_interactions_router.delete(
    "/{post_id}/like",
    response_model=LikeStatusResponse,
    status_code=status.HTTP_200_OK,
)
async def unlike_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> LikeStatusResponse:
    """Remove the authenticated user's like from a post."""
    return await interaction_service.unlike_post(
        current_user=current_user,
        post_id=post_id,
    )


@post_interactions_router.get(
    "/{post_id}/likes",
    response_model=PostLikesListResponse,
)
async def list_post_likes(
    post_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> PostLikesListResponse:
    """List users who liked a post using cursor pagination."""
    return await interaction_service.list_post_likes(
        post_id=post_id,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@post_interactions_router.post(
    "/{post_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    post_id: uuid.UUID,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> CommentResponse:
    """Create a top-level comment or single-level reply on a post."""
    return await interaction_service.create_comment(
        current_user=current_user,
        post_id=post_id,
        content=payload.content,
        parent_id=payload.parent_id,
    )


@post_interactions_router.get(
    "/{post_id}/comments",
    response_model=CommentListResponse,
)
async def list_post_comments(
    post_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> CommentListResponse:
    """List top-level comments with bounded single-level replies."""
    return await interaction_service.list_post_comments(
        post_id=post_id,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@comments_router.put("/{comment_id}", response_model=CommentResponse)
async def update_comment(
    comment_id: uuid.UUID,
    payload: CommentUpdateRequest,
    current_user: User = Depends(get_current_verified_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> CommentResponse:
    """Edit an existing comment owned by the authenticated user."""
    return await interaction_service.update_comment(
        current_user=current_user,
        comment_id=comment_id,
        content=payload.content,
    )


@comments_router.delete("/{comment_id}", response_model=MessageResponse)
async def delete_comment(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    interaction_service: InteractionService = Depends(get_interaction_service),
) -> MessageResponse:
    """Soft-delete a comment owned by the authenticated user."""
    await interaction_service.delete_comment(
        current_user=current_user,
        comment_id=comment_id,
    )
    return MessageResponse(message="Comment deleted successfully.")
