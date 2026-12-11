"""Pydantic v2 schemas for post likes and comments."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator

from app.schemas.social import SocialUserSummary


class LikeStatusResponse(BaseModel):
    """Response returned after liking or unliking a post."""

    post_id: uuid.UUID
    liked: bool
    like_count: int


class PostLikesListResponse(BaseModel):
    """Cursor-paginated list of users who liked a post."""

    items: list[SocialUserSummary]
    next_cursor: str | None = None
    has_more: bool


class CommentCreateRequest(BaseModel):
    """Payload to create a top-level comment or single-level reply."""

    content: str = Field(min_length=1, max_length=2000)
    parent_id: uuid.UUID | None = None

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        """Trim whitespace and reject blank comments."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment content cannot be empty or whitespace.")
        return cleaned


class CommentUpdateRequest(BaseModel):
    """Payload to edit an existing comment."""

    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        """Trim whitespace and reject blank comments."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment content cannot be empty or whitespace.")
        return cleaned


class CommentAuthorPublic(BaseModel):
    """Public author summary attached to a comment."""

    id: uuid.UUID
    username: str
    full_name: str | None = None
    avatar_url: str | None = None


class CommentReplyResponse(BaseModel):
    """Serialized single-level reply to a top-level comment."""

    id: uuid.UUID
    post_id: uuid.UUID
    parent_id: uuid.UUID
    content: str
    author: CommentAuthorPublic
    created_at: datetime
    updated_at: datetime


class CommentResponse(BaseModel):
    """Serialized top-level comment (or deleted placeholder preserving replies)."""

    id: uuid.UUID
    post_id: uuid.UUID
    parent_id: uuid.UUID | None = None
    content: str
    is_deleted: bool = False
    author: CommentAuthorPublic | None = None
    replies: list[CommentReplyResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CommentListResponse(BaseModel):
    """Cursor-paginated list of top-level comments with bounded replies."""

    items: list[CommentResponse]
    next_cursor: str | None = None
    has_more: bool
