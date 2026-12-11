"""Shared privacy and block authorization helpers across posts and interactions."""

import uuid

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.post import Post, PostStatus
from app.models.social import FollowStatus
from app.models.user import User
from app.repositories.social_repository import BlockRepository, FollowRepository


async def ensure_can_view_user_content(
    *,
    owner: User,
    viewer_id: uuid.UUID | None,
    follow_repo: FollowRepository,
    block_repo: BlockRepository,
) -> None:
    """Enforce account privacy and bidirectional block rules for viewing user content."""
    if not owner.is_active:
        raise NotFoundError("Resource not found.")

    if viewer_id is not None and viewer_id == owner.id:
        return

    if viewer_id is not None and await block_repo.is_blocked_either_way(viewer_id, owner.id):
        raise ForbiddenError("You do not have access to this user's content.")

    if not owner.is_private:
        return

    if viewer_id is None:
        raise ForbiddenError("This account is private.")

    rel = await follow_repo.get_relationship(viewer_id, owner.id)
    if rel is None or rel.status != FollowStatus.ACCEPTED:
        raise ForbiddenError("This account is private.")


async def ensure_can_access_post(
    *,
    post: Post | None,
    viewer_id: uuid.UUID | None,
    follow_repo: FollowRepository,
    block_repo: BlockRepository,
    allow_draft_for_owner: bool = True,
) -> Post:
    """Validate post existence, draft visibility, privacy, and block restrictions."""
    if post is None or post.deleted_at is not None:
        raise NotFoundError("Post not found.")

    if post.status == PostStatus.DRAFT:
        if not allow_draft_for_owner or post.user_id != viewer_id:
            raise NotFoundError("Post not found.")
        return post

    await ensure_can_view_user_content(
        owner=post.author,
        viewer_id=viewer_id,
        follow_repo=follow_repo,
        block_repo=block_repo,
    )
    return post
