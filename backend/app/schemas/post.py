"""Pydantic v2 schemas for posts, media, and project showcases."""

from datetime import datetime
import uuid

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    field_validator,
    model_validator,
)

from app.models.post import MediaType, PostStatus, PostType

_HTTP_URL_ADAPTER = TypeAdapter(AnyHttpUrl)


def _validate_optional_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("URL must be at most 500 characters.")
    return str(_HTTP_URL_ADAPTER.validate_python(cleaned))


class ProjectDetailsInput(BaseModel):
    """Input schema for project showcase metadata."""

    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=5000)
    github_url: str | None = Field(default=None, max_length=500)
    live_demo_url: str | None = Field(default=None, max_length=500)
    thumbnail_url: str | None = Field(default=None, max_length=500)
    technologies: list[str] = Field(default_factory=list, max_length=25)

    @field_validator("title", "description")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @field_validator("github_url", "live_demo_url", "thumbnail_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return _validate_optional_url(value)

    @field_validator("technologies")
    @classmethod
    def normalize_technologies(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        cleaned_list: list[str] = []
        for tech in value:
            cleaned = " ".join(tech.strip().split())
            if not cleaned:
                continue
            if len(cleaned) > 64:
                raise ValueError("Technology name must be at most 64 characters.")
            norm = cleaned.lower()
            if norm not in seen:
                seen.add(norm)
                cleaned_list.append(cleaned)
        return cleaned_list


class PostCreateRequest(BaseModel):
    """Payload to create a TEXT, MEDIA, or PROJECT post."""

    post_type: PostType
    content: str | None = Field(default=None, max_length=5000)
    status: PostStatus = PostStatus.PUBLISHED
    project_details: ProjectDetailsInput | None = None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_by_post_type(self) -> "PostCreateRequest":
        if self.post_type == PostType.TEXT and not self.content:
            raise ValueError("TEXT posts require non-empty content.")
        if self.post_type == PostType.PROJECT and self.project_details is None:
            raise ValueError("PROJECT posts require project_details.")
        if self.post_type != PostType.PROJECT and self.project_details is not None:
            raise ValueError("project_details is only allowed on PROJECT posts.")
        return self


class ProjectPostCreateRequest(BaseModel):
    """Dedicated payload for POST /api/v1/posts/projects."""

    content: str | None = Field(default=None, max_length=5000)
    status: PostStatus = PostStatus.PUBLISHED
    project_details: ProjectDetailsInput

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PostUpdateRequest(BaseModel):
    """Payload to update mutable post fields (post_type is immutable)."""

    content: str | None = Field(default=None, max_length=5000)
    status: PostStatus | None = None
    project_details: ProjectDetailsInput | None = None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PostAuthorPublic(BaseModel):
    """Public author summary attached to post responses."""

    id: uuid.UUID
    username: str
    full_name: str | None = None
    avatar_url: str | None = None


class PostMediaResponse(BaseModel):
    """Public media metadata response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    media_type: MediaType
    mime_type: str
    file_size: int
    width: int
    height: int
    position: int
    alt_text: str | None = None
    created_at: datetime


class ProjectTechnologyResponse(BaseModel):
    """Normalized skill associated with a project showcase."""

    id: uuid.UUID
    name: str
    normalized_name: str


class ProjectDetailsResponse(BaseModel):
    """Public project showcase metadata."""

    id: uuid.UUID
    title: str
    description: str
    github_url: str | None = None
    live_demo_url: str | None = None
    thumbnail_url: str | None = None
    technologies: list[ProjectTechnologyResponse]


class PostResponse(BaseModel):
    """Full post response with public author, media, and optional project details."""

    id: uuid.UUID
    post_type: PostType
    content: str | None = None
    status: PostStatus
    created_at: datetime
    updated_at: datetime
    author: PostAuthorPublic
    media: list[PostMediaResponse]
    project_details: ProjectDetailsResponse | None = None
    like_count: int = 0
    comment_count: int = 0
    is_liked: bool = False


class PostListResponse(BaseModel):
    """Cursor-paginated list of posts."""

    items: list[PostResponse]
    next_cursor: str | None = None
    has_more: bool
