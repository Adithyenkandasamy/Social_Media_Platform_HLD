"""Search, suggestions, search history, and explore API routes."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import (
    get_current_verified_user,
    get_optional_current_user,
)
from app.infrastructure.database import get_db_session
from app.infrastructure.storage import StorageProvider, get_storage_provider
from app.models.post import PostType
from app.models.user import User
from app.repositories.explore_repository import ExploreRepository
from app.repositories.feed_repository import FeedRepository
from app.repositories.interaction_repository import (
    CommentRepository,
    PostLikeRepository,
)
from app.repositories.search_repository import SearchHistoryRepository, SearchRepository
from app.schemas.auth import MessageResponse
from app.schemas.post import PostListResponse
from app.schemas.search import (
    DeveloperSearchListResponse,
    SearchHistoryCreateRequest,
    SearchHistoryItem,
    SearchHistoryListResponse,
    SearchSuggestionsResponse,
    TechnologySearchListResponse,
)
from app.services.explore_service import ExploreService
from app.services.feed_service import FeedService
from app.services.search_service import (
    DeveloperSearchService,
    PostSearchService,
    ProjectSearchService,
    SearchHistoryService,
    SearchSuggestionService,
    TechnologySearchService,
)

search_router = APIRouter(prefix="/search", tags=["search"])
explore_router = APIRouter(prefix="/explore", tags=["explore"])


def _build_feed_serializer(
    db_session: AsyncSession,
    storage: StorageProvider,
) -> FeedService:
    return FeedService(
        feed_repo=FeedRepository(db_session),
        like_repo=PostLikeRepository(db_session),
        comment_repo=CommentRepository(db_session),
        storage=storage,
    )


def get_developer_search_service(
    db_session: AsyncSession = Depends(get_db_session),
) -> DeveloperSearchService:
    """Wire DeveloperSearchService."""
    return DeveloperSearchService(search_repo=SearchRepository(db_session))


def get_post_search_service(
    db_session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_storage_provider),
) -> PostSearchService:
    """Wire PostSearchService."""
    return PostSearchService(
        search_repo=SearchRepository(db_session),
        feed_service=_build_feed_serializer(db_session, storage),
    )


def get_project_search_service(
    db_session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_storage_provider),
) -> ProjectSearchService:
    """Wire ProjectSearchService."""
    return ProjectSearchService(
        search_repo=SearchRepository(db_session),
        feed_service=_build_feed_serializer(db_session, storage),
    )


def get_technology_search_service(
    db_session: AsyncSession = Depends(get_db_session),
) -> TechnologySearchService:
    """Wire TechnologySearchService."""
    return TechnologySearchService(search_repo=SearchRepository(db_session))


def get_suggestion_service(
    db_session: AsyncSession = Depends(get_db_session),
) -> SearchSuggestionService:
    """Wire SearchSuggestionService."""
    repo = SearchRepository(db_session)
    return SearchSuggestionService(
        dev_search=DeveloperSearchService(search_repo=repo),
        tech_search=TechnologySearchService(search_repo=repo),
        search_repo=repo,
    )


def get_history_service(
    db_session: AsyncSession = Depends(get_db_session),
) -> SearchHistoryService:
    """Wire SearchHistoryService."""
    return SearchHistoryService(
        db_session=db_session,
        history_repo=SearchHistoryRepository(db_session),
    )


def get_explore_service(
    db_session: AsyncSession = Depends(get_db_session),
    storage: StorageProvider = Depends(get_storage_provider),
) -> ExploreService:
    """Wire ExploreService."""
    return ExploreService(
        explore_repo=ExploreRepository(db_session),
        feed_service=_build_feed_serializer(db_session, storage),
    )


@search_router.get("/developers", response_model=DeveloperSearchListResponse)
async def search_developers(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: DeveloperSearchService = Depends(get_developer_search_service),
) -> DeveloperSearchListResponse:
    """Search active accessible developer profiles and skills."""
    return await service.search(
        query=q,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@search_router.get("/posts", response_model=PostListResponse)
async def search_posts(
    q: str = Query(min_length=1, max_length=200),
    post_type: PostType | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    sort: Literal["relevance", "latest"] = Query(default="relevance"),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: PostSearchService = Depends(get_post_search_service),
) -> PostListResponse:
    """Search accessible published posts."""
    return await service.search(
        query=q,
        viewer_id=viewer.id if viewer else None,
        post_type=post_type,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        limit=limit,
        cursor=cursor,
    )


@search_router.get("/projects", response_model=PostListResponse)
async def search_projects(
    q: str | None = Query(default=None, max_length=200),
    technology: str | None = Query(default=None, max_length=64),
    username: str | None = Query(default=None, max_length=32),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: ProjectSearchService = Depends(get_project_search_service),
) -> PostListResponse:
    """Search accessible published project showcase posts."""
    return await service.search(
        query=q,
        technology=technology,
        username=username,
        date_from=date_from,
        date_to=date_to,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@search_router.get("/technologies", response_model=TechnologySearchListResponse)
async def search_technologies(
    q: str = Query(min_length=1, max_length=64),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    service: TechnologySearchService = Depends(get_technology_search_service),
) -> TechnologySearchListResponse:
    """Search normalized technology skills with developer and project counts."""
    return await service.search(query=q, limit=limit, cursor=cursor)


@search_router.get("/suggestions", response_model=SearchSuggestionsResponse)
async def search_suggestions(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=5, ge=1, le=10),
    viewer: User | None = Depends(get_optional_current_user),
    service: SearchSuggestionService = Depends(get_suggestion_service),
) -> SearchSuggestionsResponse:
    """Return bounded autocomplete suggestions across developers, tech, and projects."""
    return await service.suggest(
        query=q,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
    )


@search_router.post(
    "/history",
    response_model=SearchHistoryItem,
    status_code=status.HTTP_201_CREATED,
)
async def record_search_history(
    payload: SearchHistoryCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    service: SearchHistoryService = Depends(get_history_service),
) -> SearchHistoryItem:
    """Record a private search history entry for the authenticated user."""
    entry = await service.record_search(
        user_id=current_user.id,
        query=payload.query,
        search_type=payload.search_type,
    )
    return SearchHistoryItem.model_validate(entry)


@search_router.get("/history", response_model=SearchHistoryListResponse)
async def list_search_history(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    current_user: User = Depends(get_current_verified_user),
    service: SearchHistoryService = Depends(get_history_service),
) -> SearchHistoryListResponse:
    """List the authenticated user's private search history."""
    return await service.list_history(
        user_id=current_user.id,
        limit=limit,
        cursor=cursor,
    )


@search_router.delete("/history", response_model=MessageResponse)
async def clear_search_history(
    current_user: User = Depends(get_current_verified_user),
    service: SearchHistoryService = Depends(get_history_service),
) -> MessageResponse:
    """Clear all search history entries for the authenticated user."""
    await service.clear_history(user_id=current_user.id)
    return MessageResponse(message="Search history cleared.")


@explore_router.get("/developers", response_model=DeveloperSearchListResponse)
async def explore_developers(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: ExploreService = Depends(get_explore_service),
) -> DeveloperSearchListResponse:
    """Discover active public developers ranked deterministically."""
    return await service.explore_developers(
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@explore_router.get("/posts", response_model=PostListResponse)
async def explore_posts(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: ExploreService = Depends(get_explore_service),
) -> PostListResponse:
    """Discover accessible published posts ranked deterministically."""
    return await service.explore_posts(
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )


@explore_router.get("/projects", response_model=PostListResponse)
async def explore_projects(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None),
    viewer: User | None = Depends(get_optional_current_user),
    service: ExploreService = Depends(get_explore_service),
) -> PostListResponse:
    """Discover accessible published project showcases ranked deterministically."""
    return await service.explore_projects(
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )
