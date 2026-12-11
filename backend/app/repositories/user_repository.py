"""User repository for async SQLAlchemy persistence operations."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.user import User


class UserRepository:
    """Encapsulates database queries and mutations for User entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Fetch a user by primary key UUID."""
        stmt = select(User).where(User.id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """Fetch a user by normalized email address."""
        stmt = select(User).where(User.email == email)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        """Fetch a user by username."""
        stmt = select(User).where(User.username == username)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_usernames(self, usernames: list[str]) -> list[User]:
        """Batch-fetch active users by normalized usernames."""
        if not usernames:
            return []
        stmt = select(User).where(User.username.in_(usernames), User.is_active.is_(True))
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        email: str,
        username: str,
        hashed_password: str,
    ) -> User:
        """Persist a new User, translating uniqueness violations to ConflictError."""
        user = User(
            email=email,
            username=username,
            hashed_password=hashed_password,
        )
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("An account with this email or username already exists.") from exc
        return user

    async def mark_verified(self, user: User) -> User:
        """Mark the user's email address as verified."""
        user.is_verified = True
        await self._session.flush()
        return user

    async def update_password(self, user: User, hashed_password: str) -> User:
        """Update the user's Argon2id password hash."""
        user.hashed_password = hashed_password
        await self._session.flush()
        return user
