"""RefreshSession repository for async SQLAlchemy persistence operations."""

from datetime import datetime
import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_session import RefreshSession


class RefreshSessionRepository:
    """Encapsulates persistence for refresh token sessions and family revocation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        family_id: uuid.UUID,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshSession:
        """Create and flush a new refresh session record."""
        refresh_session = RefreshSession(
            user_id=user_id,
            token_hash=token_hash,
            family_id=family_id,
            expires_at=expires_at,
            user_agent=user_agent[:512] if user_agent else None,
            ip_address=ip_address[:45] if ip_address else None,
        )
        self._session.add(refresh_session)
        await self._session.flush()
        return refresh_session

    async def get_by_token_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> RefreshSession | None:
        """Fetch a refresh session by SHA-256 token hash, optionally locking the row."""
        stmt = select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, session_id: uuid.UUID) -> RefreshSession | None:
        """Fetch a refresh session by primary key UUID."""
        stmt = select(RefreshSession).where(RefreshSession.id == session_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_active_for_user(
        self,
        user_id: uuid.UUID,
        now: datetime,
    ) -> list[RefreshSession]:
        """List non-revoked, non-expired refresh sessions for a user."""
        stmt = (
            select(RefreshSession)
            .where(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
                RefreshSession.expires_at > now,
            )
            .order_by(RefreshSession.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def revoke_session(
        self,
        refresh_session: RefreshSession,
        revoked_at: datetime,
    ) -> None:
        """Mark a single refresh session as revoked."""
        refresh_session.revoked_at = revoked_at
        await self._session.flush()

    async def claim_for_rotation(
        self,
        session_id: uuid.UUID,
        revoked_at: datetime,
    ) -> bool:
        """Atomically revoke an active session for rotation; return True if claimed."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.id == session_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0) == 1

    async def revoke_family(self, family_id: uuid.UUID, revoked_at: datetime) -> int:
        """Revoke all active sessions belonging to a token family."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.family_id == family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)

    async def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> int:
        """Revoke all active refresh sessions for a user."""
        stmt = (
            update(RefreshSession)
            .where(
                RefreshSession.user_id == user_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
