"""Pydantic v2 schemas for search, suggestions, history, and explore."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.search import SearchType
from app.schemas.social import SocialUserSummary


class DeveloperSearchListResponse(BaseModel):
    """Cursor-paginated list of matching public developer summaries."""

    items: list[SocialUserSummary]
    next_cursor: str | None = None
    has_more: bool


class TechnologySearchItem(BaseModel):
    """Matching normalized technology with developer and project usage counts."""

    id: uuid.UUID
    name: str
    normalized_name: str
    developer_count: int
    project_count: int


class TechnologySearchListResponse(BaseModel):
    """Cursor-paginated list of matching technologies."""

    items: list[TechnologySearchItem]
    next_cursor: str | None = None
    has_more: bool


class ProjectSuggestionItem(BaseModel):
    """Lightweight project suggestion entry."""

    id: uuid.UUID
    title: str
    author_username: str


class SearchSuggestionsResponse(BaseModel):
    """Bounded autocomplete suggestions across developers, technologies, and projects."""

    developers: list[SocialUserSummary]
    technologies: list[TechnologySearchItem]
    projects: list[ProjectSuggestionItem]


class SearchHistoryCreateRequest(BaseModel):
    """Payload to record a search history entry."""

    query: str = Field(min_length=1, max_length=200)
    search_type: SearchType = SearchType.ALL

    @field_validator("query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        """Trim whitespace and reject blank search queries."""
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Search query cannot be empty.")
        return cleaned


class SearchHistoryItem(BaseModel):
    """Serialized private search history entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    query: str
    search_type: SearchType
    created_at: datetime


class SearchHistoryListResponse(BaseModel):
    """Cursor-paginated list of private search history entries."""

    items: list[SearchHistoryItem]
    next_cursor: str | None = None
    has_more: bool
