"""Business logic service for the follow system, requests, and user blocking."""

import base64
from datetime import datetime, timezone
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.social import Block, Follow, FollowStatus
from app.models.user import User
from app.repositories.social_repository import BlockRepository, FollowRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService
from app.schemas.social import (
    BlockedUsersListResponse,
    FollowRequestItem,
    FollowRequestListResponse,
    FollowStatusResponse,
    SocialUserListResponse,
    SocialUserSummary,
)


def _encode_cursor(created_at: datetime, record_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{record_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, id_str = decoded.split("|", 1)
        return datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


def _to_user_summary(user: User) -> SocialUserSummary:
    profile = user.profile
    return SocialUserSummary(
        id=user.id,
        username=user.username,
        full_name=profile.full_name if profile else None,
        headline=profile.headline if profile else None,
        avatar_url=profile.avatar_url if profile else None,
    )


class SocialService:
    """Orchestrates follow relationships, privacy rules, and blocking."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        user_repo: UserRepository,
        follow_repo: FollowRepository,
        block_repo: BlockRepository,
        notification_service: NotificationService | None = None,
    ) -> None:
        self._db = db_session
        self._users = user_repo
        self._follows = follow_repo
        self._blocks = block_repo
        self._notifications = notification_service or NotificationService(
            db_session=db_session,
            user_repo=user_repo,
            follow_repo=follow_repo,
            block_repo=block_repo,
        )

    async def _get_active_target(self, username: str) -> User:
        user = await self._users.get_by_username(username.strip().lower())
        if user is None or not user.is_active:
            raise NotFoundError("User not found.")
        return user

    async def follow_user(self, *, current_user: User, target_username: str) -> Follow:
        """Create an ACCEPTED follow (public) or PENDING request (private)."""
        target = await self._get_active_target(target_username)
        if target.id == current_user.id:
            raise BadRequestError("You cannot follow yourself.")

        if await self._blocks.is_blocked_either_way(current_user.id, target.id):
            raise ForbiddenError("Cannot follow this user due to block restrictions.")

        existing = await self._follows.get_relationship(current_user.id, target.id)
        if existing is not None:
            raise ConflictError("Follow relationship or pending request already exists.")

        now = datetime.now(timezone.utc)
        status = FollowStatus.PENDING if target.is_private else FollowStatus.ACCEPTED
        accepted_at = None if target.is_private else now

        follow = await self._follows.create_follow(
            follower_id=current_user.id,
            followed_id=target.id,
            status=status,
            accepted_at=accepted_at,
        )
        if status == FollowStatus.ACCEPTED:
            notified = await self._notifications.notify_follow(
                actor=current_user,
                recipient_id=target.id,
                follow_id=follow.id,
            )
        else:
            notified = await self._notifications.notify_follow_request(
                actor=current_user,
                recipient_id=target.id,
                request_id=follow.id,
            )
        await self._db.commit()
        await self._db.refresh(follow)
        if notified is not None:
            await self._notifications.invalidate_unread_cache({notified})
        return follow

    async def unfollow_user(self, *, current_user: User, target_username: str) -> None:
        """Remove an existing follow or pending request gracefully."""
        target = await self._get_active_target(target_username)
        existing = await self._follows.get_relationship(current_user.id, target.id)
        if existing is None:
            return
        await self._follows.delete_follow(existing)
        await self._db.commit()

    async def list_follow_requests(
        self,
        *,
        current_user: User,
        limit: int = 20,
        cursor: str | None = None,
    ) -> FollowRequestListResponse:
        """List incoming PENDING follow requests for the authenticated user."""
        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._follows.list_incoming_requests_cursor(
            current_user.id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )
        items = [
            FollowRequestItem(
                id=row.id,
                follower=_to_user_summary(row.follower),
                created_at=row.created_at,
            )
            for row in page
        ]
        return FollowRequestListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def accept_follow_request(
        self,
        *,
        current_user: User,
        request_id: uuid.UUID,
    ) -> Follow:
        """Accept an incoming PENDING follow request owned by current_user."""
        follow = await self._follows.get_by_id(request_id, for_update=True)
        if follow is None:
            raise NotFoundError("Follow request not found.")
        if follow.followed_id != current_user.id:
            raise ForbiddenError("You do not have permission to accept this request.")

        if await self._blocks.is_blocked_either_way(follow.follower_id, current_user.id):
            raise ForbiddenError("Cannot accept request due to block restrictions.")

        now = datetime.now(timezone.utc)
        claimed = await self._follows.claim_pending_acceptance(follow.id, now)
        if not claimed:
            raise ConflictError("Follow request is no longer pending.")

        notified = await self._notifications.notify_follow_accepted(
            actor=current_user,
            recipient_id=follow.follower_id,
            follow_id=follow.id,
        )
        await self._db.commit()
        if notified is not None:
            await self._notifications.invalidate_unread_cache({notified})
        updated = await self._follows.get_by_id(follow.id)
        assert updated is not None
        return updated

    async def reject_follow_request(
        self,
        *,
        current_user: User,
        request_id: uuid.UUID,
    ) -> None:
        """Reject and remove an incoming PENDING follow request owned by current_user."""
        follow = await self._follows.get_by_id(request_id, for_update=True)
        if follow is None:
            raise NotFoundError("Follow request not found.")
        if follow.followed_id != current_user.id:
            raise ForbiddenError("You do not have permission to reject this request.")

        deleted = await self._follows.delete_pending_request(follow.id)
        if not deleted:
            raise ConflictError("Follow request is no longer pending.")

        await self._db.commit()

    async def _ensure_can_view_social_list(
        self,
        *,
        target: User,
        viewer: User | None,
    ) -> None:
        if viewer is not None and await self._blocks.is_blocked_either_way(viewer.id, target.id):
            raise ForbiddenError("You do not have access to this user's social graph.")

        if not target.is_private:
            return

        if viewer is None:
            raise ForbiddenError("This account is private.")
        if viewer.id == target.id:
            return

        rel = await self._follows.get_relationship(viewer.id, target.id)
        if rel is None or rel.status != FollowStatus.ACCEPTED:
            raise ForbiddenError("This account is private.")

    async def list_followers(
        self,
        *,
        target_username: str,
        viewer: User | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> SocialUserListResponse:
        """List ACCEPTED followers for target_username respecting privacy and blocks."""
        target = await self._get_active_target(target_username)
        await self._ensure_can_view_social_list(target=target, viewer=viewer)

        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._follows.list_followers_cursor(
            target.id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )
        items = [_to_user_summary(row.follower) for row in page]
        return SocialUserListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def list_following(
        self,
        *,
        target_username: str,
        viewer: User | None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> SocialUserListResponse:
        """List ACCEPTED accounts followed by target_username respecting privacy and blocks."""
        target = await self._get_active_target(target_username)
        await self._ensure_can_view_social_list(target=target, viewer=viewer)

        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._follows.list_following_cursor(
            target.id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )
        items = [_to_user_summary(row.followed) for row in page]
        return SocialUserListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_follow_status(
        self,
        *,
        current_user: User,
        target_username: str,
    ) -> FollowStatusResponse:
        """Return bidirectional follow and block status between current_user and target."""
        target = await self._get_active_target(target_username)

        outgoing = await self._follows.get_relationship(current_user.id, target.id)
        incoming = await self._follows.get_relationship(target.id, current_user.id)
        has_blocked = (
            await self._blocks.get_block(current_user.id, target.id) is not None
        )
        is_blocked = (
            await self._blocks.get_block(target.id, current_user.id) is not None
        )

        return FollowStatusResponse(
            is_following=outgoing is not None and outgoing.status == FollowStatus.ACCEPTED,
            is_followed_by=incoming is not None and incoming.status == FollowStatus.ACCEPTED,
            is_following_request_pending=(
                outgoing is not None and outgoing.status == FollowStatus.PENDING
            ),
            is_followed_by_request_pending=(
                incoming is not None and incoming.status == FollowStatus.PENDING
            ),
            is_blocked=is_blocked,
            has_blocked=has_blocked,
        )

    async def block_user(self, *, current_user: User, target_username: str) -> Block:
        """Block target user and atomically remove any follow/request in both directions."""
        target = await self._get_active_target(target_username)
        if target.id == current_user.id:
            raise BadRequestError("You cannot block yourself.")

        block = await self._blocks.create_block(
            blocker_id=current_user.id,
            blocked_id=target.id,
        )
        await self._follows.delete_between_users(current_user.id, target.id)
        await self._db.commit()
        await self._db.refresh(block)
        return block

    async def unblock_user(self, *, current_user: User, target_username: str) -> None:
        """Remove a block without restoring previous follow relationships."""
        target = await self._get_active_target(target_username)
        removed = await self._blocks.delete_block(
            blocker_id=current_user.id,
            blocked_id=target.id,
        )
        if not removed:
            raise NotFoundError("Block relationship not found.")
        await self._db.commit()

    async def list_blocked_users(
        self,
        *,
        current_user: User,
        limit: int = 20,
        cursor: str | None = None,
    ) -> BlockedUsersListResponse:
        """List users blocked by current_user using cursor pagination."""
        cursor_ts, cursor_id = _decode_cursor(cursor) if cursor else (None, None)
        rows = await self._blocks.list_blocked_cursor(
            current_user.id,
            limit=limit,
            cursor_created_at=cursor_ts,
            cursor_id=cursor_id,
        )
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1].created_at, page[-1].id) if has_more and page else None
        )
        items = [_to_user_summary(row.blocked) for row in page]
        return BlockedUsersListResponse(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )
