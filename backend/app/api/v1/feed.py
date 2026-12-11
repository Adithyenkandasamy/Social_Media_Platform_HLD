"""Personalized, chronological, and project feed API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    get_current_verified_user,
    get_optional_current_user,
)
from app.infrastructure.database import get_db_session
from app.infrastructure.storage import StorageProvider, get_storage_provider
from app.models.user import User
from app.repositories.feed_repository import FeedRepository
from app.repositories.interaction_repository import (
    CommentRepository,
    PostLikeRepository,
)
from app.schemas.post import PostListResponse
from app.services.feed_service import FeedService

router = APIRouter(prefix="/feed", tags=["feed"])


def get_feed_service(
    db_session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_storage_provider),
) -> FeedService:
    """Wire FeedService with repositories and storage provider."""
    return FeedService(
        feed_repo=FeedRepository(db_session),
        like_repo=PostLikeRepository(db_session),
        comment_repo=CommentRepository(db_session),
        storage=storage,
    )


@router.get("/following", response_model=PostListResponse)
async def get_following_feed(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    feed_service: FeedService = Depends(get_feed_service),
) -> PostListResponse:
    """Return chronological posts from followed developers and the current user."""
    return await feed_service.get_following_feed(
        viewer_id=current_user.id,
        limit=limit,
        cursor=cursor,
    )


@router.get("/for-you", response_model=PostListResponse)
async def get_for_you_feed(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    feed_service: FeedService = Depends(get_feed_service),
) -> PostListResponse:
    """Return relevance-ranked discovery posts outside the user's following list."""
    return await feed_service.get_for_you_feed(
        viewer_id=current_user.id,
        limit=limit,
        cursor=cursor,
    )


@router.get("/latest", response_model=PostListResponse)
async def get_latest_feed(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    feed_service: FeedService = Depends(get_feed_service),
) -> PostListResponse:
    """Return recent publicly accessible posts sorted chronologically."""
    return await feed_service.get_latest_feed(
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@router.get("/projects", response_model=PostListResponse)
async def get_projects_feed(
    skill: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    feed_service: FeedService = Depends(get_feed_service),
) -> PostListResponse:
    """Return published project showcase posts, optionally filtered by skill."""
    return await feed_service.get_projects_feed(
        viewer_id=viewer.id if viewer else None,
        skill=skill,
        limit=limit,
        cursor=cursor,
    )
