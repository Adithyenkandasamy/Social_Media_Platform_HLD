"""Posts, project showcases, and media upload API routes."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_verified_user, get_optional_current_user
from app.core.config import Settings
from app.infrastructure.database import get_db_session
from app.infrastructure.rate_limit import rate_limit
from app.infrastructure.storage import StorageProvider, get_storage_provider
from app.models.user import User
from app.repositories.post_repository import PostRepository
from app.repositories.profile_repository import SkillRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import MessageResponse
from app.schemas.post import (
    PostCreateRequest,
    PostListResponse,
    PostMediaResponse,
    PostResponse,
    PostUpdateRequest,
    ProjectPostCreateRequest,
)
from app.services.notification_service import NotificationService
from app.services.post_service import PostService

router = APIRouter(prefix="/posts", tags=["posts"])
users_posts_router = APIRouter(prefix="/users", tags=["posts"])


def get_post_service(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_storage_provider),
) -> PostService:
    """Wire PostService with repositories, storage provider, and settings."""
    settings: Settings = request.app.state.settings
    redis_client = getattr(request.app.state, "redis_client", None)
    return PostService(
        db_session=db_session,
        post_repo=PostRepository(db_session),
        user_repo=UserRepository(db_session),
        skill_repo=SkillRepository(db_session),
        storage=storage,
        settings=settings,
        notification_service=NotificationService(
            db_session=db_session,
            redis_client=redis_client,
        ),
    )


@router.post(
    "/",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_post(
    payload: PostCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> PostResponse:
    """Create a text, media, or project post."""
    return await post_service.create_post(user=current_user, payload=payload)


@router.post(
    "/projects",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_post(
    payload: ProjectPostCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> PostResponse:
    """Create a project showcase post with normalized technology skills."""
    return await post_service.create_project_post(user=current_user, payload=payload)


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: uuid.UUID,
    viewer: User | None = Depends(get_optional_current_user),
    post_service: PostService = Depends(get_post_service),
) -> PostResponse:
    """Retrieve a published post (or draft if requested by its owner)."""
    return await post_service.get_post(
        post_id=post_id,
        viewer_id=viewer.id if viewer else None,
    )


@router.put("/{post_id}", response_model=PostResponse)
async def update_post(
    post_id: uuid.UUID,
    payload: PostUpdateRequest,
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> PostResponse:
    """Update mutable fields on a post owned by the authenticated user."""
    return await post_service.update_post(
        user=current_user,
        post_id=post_id,
        payload=payload,
    )


@router.delete("/{post_id}", response_model=MessageResponse)
async def delete_post(
    post_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> MessageResponse:
    """Soft-delete a post owned by the authenticated user."""
    await post_service.delete_post(user=current_user, post_id=post_id)
    return MessageResponse(message="Post deleted successfully.")


@router.post(
    "/{post_id}/media",
    response_model=PostMediaResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(
            rate_limit(
                "media_upload",
                limit_attr="RATE_LIMIT_MEDIA_UPLOAD_LIMIT",
                window_attr="RATE_LIMIT_MEDIA_UPLOAD_WINDOW",
            )
        )
    ],
)
async def upload_post_media(
    post_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    alt_text: str | None = Form(default=None, max_length=500),
    position: int | None = Form(default=None, ge=0),
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> PostMediaResponse:
    """Upload and validate an image attachment for a MEDIA or PROJECT post."""
    settings: Settings = request.app.state.settings
    # Read at most max_size + 1 bytes to prevent unbounded memory exhaustion
    data = await file.read(settings.MEDIA_MAX_FILE_SIZE_BYTES + 1)
    return await post_service.upload_post_media(
        user=current_user,
        post_id=post_id,
        data=data,
        alt_text=alt_text,
        position=position,
    )


@router.delete("/{post_id}/media/{media_id}", response_model=MessageResponse)
async def delete_post_media(
    post_id: uuid.UUID,
    media_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    post_service: PostService = Depends(get_post_service),
) -> MessageResponse:
    """Delete a media attachment owned by the authenticated user."""
    await post_service.delete_post_media(
        user=current_user,
        post_id=post_id,
        media_id=media_id,
    )
    return MessageResponse(message="Media deleted successfully.")


@users_posts_router.get("/{username}/posts", response_model=PostListResponse)
async def list_user_posts(
    username: str,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    post_service: PostService = Depends(get_post_service),
) -> PostListResponse:
    """List a developer's posts using cursor-based pagination."""
    return await post_service.list_user_posts(
        username=username,
        limit=limit,
        cursor=cursor,
        viewer_id=viewer.id if viewer else None,
    )
