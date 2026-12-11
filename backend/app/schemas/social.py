"""Pydantic v2 schemas for follow relationships, requests, and blocks."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.models.social import FollowStatus


class SocialUserSummary(BaseModel):
    """Public developer summary returned in follower, following, and block lists."""

    id: uuid.UUID
    username: str
    full_name: str | None = None
    headline: str | None = None
    avatar_url: str | None = None


class FollowResponse(BaseModel):
    """Serialized follow relationship or pending request."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    follower_id: uuid.UUID
    followed_id: uuid.UUID
    status: FollowStatus
    created_at: datetime
    accepted_at: datetime | None = None


class FollowRequestItem(BaseModel):
    """Incoming pending follow request item."""

    id: uuid.UUID
    follower: SocialUserSummary
    created_at: datetime


class FollowRequestListResponse(BaseModel):
    """Cursor-paginated list of incoming pending follow requests."""

    items: list[FollowRequestItem]
    next_cursor: str | None = None
    has_more: bool


class SocialUserListResponse(BaseModel):
    """Cursor-paginated list of followers or following users."""

    items: list[SocialUserSummary]
    next_cursor: str | None = None
    has_more: bool


class FollowStatusResponse(BaseModel):
    """Relationship status between the authenticated user and a target user."""

    is_following: bool
    is_followed_by: bool
    is_following_request_pending: bool
    is_followed_by_request_pending: bool
    is_blocked: bool
    has_blocked: bool


class BlockResponse(BaseModel):
    """Serialized block relationship."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    blocker_id: uuid.UUID
    blocked_id: uuid.UUID
    created_at: datetime


class BlockedUsersListResponse(BaseModel):
    """Cursor-paginated list of blocked users."""

    items: list[SocialUserSummary]
    next_cursor: str | None = None
    has_more: bool
