"""Repositories for Follow and Block social graph operations."""

from datetime import datetime
import uuid

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.exceptions import ConflictError
from app.models.social import Block, Follow, FollowStatus
from app.models.user import User


class FollowRepository:
    """Encapsulates async SQLAlchemy queries for Follow relationships."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_relationship(
        self,
        follower_id: uuid.UUID,
        followed_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Follow | None:
        """Fetch a directed Follow record between follower and followed."""
        stmt = select(Follow).where(
            Follow.follower_id == follower_id,
            Follow.followed_id == followed_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(
        self,
        follow_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Follow | None:
        """Fetch a Follow record by primary key."""
        stmt = select(Follow).where(Follow.id == follow_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_follow(
        self,
        *,
        follower_id: uuid.UUID,
        followed_id: uuid.UUID,
        status: FollowStatus,
        accepted_at: datetime | None,
    ) -> Follow:
        """Create a Follow record, translating duplicate key violations to ConflictError."""
        follow = Follow(
            follower_id=follower_id,
            followed_id=followed_id,
            status=status,
            accepted_at=accepted_at,
        )
        self._session.add(follow)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("Follow relationship already exists.") from exc
        return follow

    async def claim_pending_acceptance(
        self,
        follow_id: uuid.UUID,
        accepted_at: datetime,
    ) -> bool:
        """Atomically transition a PENDING follow request to ACCEPTED."""
        stmt = (
            update(Follow)
            .where(
                Follow.id == follow_id,
                Follow.status == FollowStatus.PENDING,
            )
            .values(
                status=FollowStatus.ACCEPTED,
                accepted_at=accepted_at,
                updated_at=accepted_at,
            )
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0) == 1

    async def delete_pending_request(self, follow_id: uuid.UUID) -> bool:
        """Atomically delete a PENDING follow request; return True if deleted."""
        stmt = delete(Follow).where(
            Follow.id == follow_id,
            Follow.status == FollowStatus.PENDING,
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0) == 1

    async def delete_follow(self, follow: Follow) -> None:
        """Delete a Follow record."""
        await self._session.delete(follow)
        await self._session.flush()

    async def delete_between_users(
        self,
        user_a_id: uuid.UUID,
        user_b_id: uuid.UUID,
    ) -> int:
        """Remove all follow relationships/requests in either direction between two users."""
        stmt = delete(Follow).where(
            or_(
                and_(Follow.follower_id == user_a_id, Follow.followed_id == user_b_id),
                and_(Follow.follower_id == user_b_id, Follow.followed_id == user_a_id),
            )
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

    async def list_incoming_requests_cursor(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Follow]:
        """List incoming PENDING follow requests with eager-loaded follower profiles."""
        stmt = (
            select(Follow)
            .options(joinedload(Follow.follower).joinedload(User.profile))
            .where(
                Follow.followed_id == user_id,
                Follow.status == FollowStatus.PENDING,
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Follow.created_at < cursor_created_at,
                    and_(Follow.created_at == cursor_created_at, Follow.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Follow.created_at.desc(), Follow.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_followers_cursor(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Follow]:
        """List ACCEPTED followers for a user with eager-loaded profiles."""
        stmt = (
            select(Follow)
            .options(joinedload(Follow.follower).joinedload(User.profile))
            .where(
                Follow.followed_id == user_id,
                Follow.status == FollowStatus.ACCEPTED,
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Follow.created_at < cursor_created_at,
                    and_(Follow.created_at == cursor_created_at, Follow.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Follow.created_at.desc(), Follow.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_following_cursor(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Follow]:
        """List ACCEPTED accounts a user is following with eager-loaded profiles."""
        stmt = (
            select(Follow)
            .options(joinedload(Follow.followed).joinedload(User.profile))
            .where(
                Follow.follower_id == user_id,
                Follow.status == FollowStatus.ACCEPTED,
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Follow.created_at < cursor_created_at,
                    and_(Follow.created_at == cursor_created_at, Follow.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Follow.created_at.desc(), Follow.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count_followers(self, user_id: uuid.UUID) -> int:
        """Count ACCEPTED followers for a user via DB aggregate."""
        stmt = select(func.count(Follow.id)).where(
            Follow.followed_id == user_id,
            Follow.status == FollowStatus.ACCEPTED,
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    async def count_following(self, user_id: uuid.UUID) -> int:
        """Count ACCEPTED following relationships for a user via DB aggregate."""
        stmt = select(func.count(Follow.id)).where(
            Follow.follower_id == user_id,
            Follow.status == FollowStatus.ACCEPTED,
        )
        result = await self._session.execute(stmt)
        return int(result.scalar_one())


class BlockRepository:
    """Encapsulates async SQLAlchemy queries for Block relationships."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_block(
        self,
        blocker_id: uuid.UUID,
        blocked_id: uuid.UUID,
    ) -> Block | None:
        """Fetch a directed Block record."""
        stmt = select(Block).where(
            Block.blocker_id == blocker_id,
            Block.blocked_id == blocked_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def is_blocked_either_way(
        self,
        user_a_id: uuid.UUID,
        user_b_id: uuid.UUID,
    ) -> bool:
        """Return True if either user has blocked the other."""
        stmt = select(Block.id).where(
            or_(
                and_(Block.blocker_id == user_a_id, Block.blocked_id == user_b_id),
                and_(Block.blocker_id == user_b_id, Block.blocked_id == user_a_id),
            )
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def create_block(
        self,
        *,
        blocker_id: uuid.UUID,
        blocked_id: uuid.UUID,
    ) -> Block:
        """Create a Block record, translating duplicate key violations to ConflictError."""
        block = Block(blocker_id=blocker_id, blocked_id=blocked_id)
        self._session.add(block)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("User is already blocked.") from exc
        return block

    async def delete_block(
        self,
        *,
        blocker_id: uuid.UUID,
        blocked_id: uuid.UUID,
    ) -> bool:
        """Delete a Block record; return True if a record was removed."""
        stmt = delete(Block).where(
            Block.blocker_id == blocker_id,
            Block.blocked_id == blocked_id,
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0) == 1

    async def list_blocked_cursor(
        self,
        blocker_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Block]:
        """List users blocked by blocker_id with eager-loaded profiles."""
        stmt = (
            select(Block)
            .options(joinedload(Block.blocked).joinedload(User.profile))
            .where(Block.blocker_id == blocker_id)
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Block.created_at < cursor_created_at,
                    and_(Block.created_at == cursor_created_at, Block.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Block.created_at.desc(), Block.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
