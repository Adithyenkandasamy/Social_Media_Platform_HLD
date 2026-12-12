"""Transport-independent authentication and identity service."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.infrastructure.email import EmailSender
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository

_EMAIL_VERIFY_PREFIX = "verify:email:"
_PASSWORD_RESET_PREFIX = "reset:pw:"


@dataclass(frozen=True)
class AuthTokens:
    """Internal token pair returned by AuthService to transport adapters."""

    access_token: str
    refresh_token: str
    expires_in: int


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite tests) to UTC-aware."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class AuthService:
    """Orchestrates registration, verification, login, token rotation, and sessions."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        user_repo: UserRepository,
        session_repo: RefreshSessionRepository,
        redis_client: Redis,
        email_sender: EmailSender,
        settings: Settings,
    ) -> None:
        self._db = db_session
        self._users = user_repo
        self._sessions = session_repo
        self._redis = redis_client
        self._email = email_sender
        self._settings = settings

    async def register(self, *, email: str, username: str, password: str) -> User:
        """Register a new user, store a hashed verification token, and queue email."""
        if await self._users.get_by_email(email) is not None:
            raise ConflictError("An account with this email or username already exists.")
        if await self._users.get_by_username(username) is not None:
            raise ConflictError("An account with this email or username already exists.")

        password_hash = hash_password(password)
        user = await self._users.create(
            email=email,
            username=username,
            hashed_password=password_hash,
        )

        if self._settings.AUTO_VERIFY_EMAIL and self._settings.ENVIRONMENT != "production":
            await self._users.mark_verified(user)
            await self._db.commit()
            await self._db.refresh(user)
            return user

        raw_token = generate_opaque_token()
        token_key = f"{_EMAIL_VERIFY_PREFIX}{hash_token(raw_token)}"
        try:
            await self._redis.set(
                token_key,
                str(user.id),
                ex=self._settings.EMAIL_VERIFY_TOKEN_EXPIRE_SECONDS,
            )
        except RedisError as exc:
            await self._db.rollback()
            raise ServiceUnavailableError("Verification service is temporarily unavailable.") from exc

        await self._db.commit()
        await self._db.refresh(user)
        await self._email.send_verification_email(user.email, raw_token)
        return user

    async def verify_email(self, *, token: str) -> str:
        """Verify a user's email address using a single-use Redis-backed token."""
        token_key = f"{_EMAIL_VERIFY_PREFIX}{hash_token(token)}"
        try:
            user_id_raw = await self._redis.getdel(token_key)
        except RedisError as exc:
            raise ServiceUnavailableError("Verification service is temporarily unavailable.") from exc

        if not user_id_raw:
            raise BadRequestError("Invalid or expired verification token.")

        try:
            user_id = uuid.UUID(str(user_id_raw))
        except ValueError as exc:
            raise BadRequestError("Invalid verification token.") from exc

        user = await self._users.get_by_id(user_id)
        if user is None:
            raise BadRequestError("Invalid verification token.")

        if user.is_verified:
            return "Email is already verified."

        await self._users.mark_verified(user)
        await self._db.commit()
        return "Email verified successfully."

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokens:
        """Authenticate a user and issue an access token + opaque refresh session."""
        user = await self._users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            raise ForbiddenError("Account is inactive.")

        if not user.is_verified:
            raise ForbiddenError("Email address is not verified.")

        raw_refresh = generate_opaque_token()
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=self._settings.REFRESH_TOKEN_EXPIRE_DAYS)

        await self._sessions.create(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            family_id=uuid.uuid4(),
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        await self._db.commit()

        access_token = create_access_token(str(user.id), self._settings)
        return AuthTokens(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=self._settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def refresh(
        self,
        *,
        raw_refresh_token: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokens:
        """Atomically rotate a refresh token and detect token reuse."""
        now = datetime.now(timezone.utc)
        token_digest = hash_token(raw_refresh_token)
        session = await self._sessions.get_by_token_hash(token_digest, for_update=True)

        if session is None:
            raise UnauthorizedError("Invalid refresh token.")

        if session.revoked_at is not None:
            # Reuse detected: revoke the entire token family and commit before raising.
            await self._sessions.revoke_family(session.family_id, now)
            await self._db.commit()
            raise UnauthorizedError("Refresh token reuse detected. Session family revoked.")

        if _ensure_utc(session.expires_at) <= now:
            await self._sessions.revoke_session(session, now)
            await self._db.commit()
            raise UnauthorizedError("Refresh token has expired.")

        user = await self._users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            await self._sessions.revoke_family(session.family_id, now)
            await self._db.commit()
            raise UnauthorizedError("Account is inactive or unavailable.")

        claimed = await self._sessions.claim_for_rotation(session.id, now)
        if not claimed:
            await self._sessions.revoke_family(session.family_id, now)
            await self._db.commit()
            raise UnauthorizedError("Refresh token reuse detected. Session family revoked.")
        new_raw_refresh = generate_opaque_token()
        new_expires_at = now + timedelta(days=self._settings.REFRESH_TOKEN_EXPIRE_DAYS)
        await self._sessions.create(
            user_id=user.id,
            token_hash=hash_token(new_raw_refresh),
            family_id=session.family_id,
            expires_at=new_expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        await self._db.commit()

        access_token = create_access_token(str(user.id), self._settings)
        return AuthTokens(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            expires_in=self._settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    async def logout(self, *, raw_refresh_token: str | None) -> None:
        """Revoke the current refresh session if present."""
        if not raw_refresh_token:
            return
        session = await self._sessions.get_by_token_hash(
            hash_token(raw_refresh_token), for_update=True
        )
        if session is not None and session.revoked_at is None:
            await self._sessions.revoke_session(session, datetime.now(timezone.utc))
            await self._db.commit()

    async def logout_all(self, *, user_id: uuid.UUID) -> int:
        """Revoke all active refresh sessions for a user."""
        count = await self._sessions.revoke_all_for_user(user_id, datetime.now(timezone.utc))
        await self._db.commit()
        return count

    async def list_sessions(self, *, user_id: uuid.UUID) -> list[RefreshSession]:
        """List all active refresh sessions for a user."""
        return await self._sessions.list_active_for_user(user_id, datetime.now(timezone.utc))

    async def revoke_session(self, *, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        """Revoke a specific session owned by the authenticated user."""
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            raise NotFoundError("Session not found.")
        if session.user_id != user_id:
            raise ForbiddenError("You do not have permission to revoke this session.")
        if session.revoked_at is None:
            await self._sessions.revoke_session(session, datetime.now(timezone.utc))
            await self._db.commit()

    async def forgot_password(self, *, email: str) -> None:
        """Initiate password reset without leaking whether the email exists."""
        user = await self._users.get_by_email(email)
        if user is None or not user.is_active:
            return

        raw_token = generate_opaque_token()
        token_key = f"{_PASSWORD_RESET_PREFIX}{hash_token(raw_token)}"
        try:
            await self._redis.set(
                token_key,
                str(user.id),
                ex=self._settings.PASSWORD_RESET_TOKEN_EXPIRE_SECONDS,
            )
        except RedisError as exc:
            raise ServiceUnavailableError(
                "Password reset service is temporarily unavailable."
            ) from exc

        await self._email.send_password_reset_email(user.email, raw_token)

    async def reset_password(self, *, token: str, new_password: str) -> None:
        """Consume reset token, update password hash, and revoke all user sessions."""
        token_key = f"{_PASSWORD_RESET_PREFIX}{hash_token(token)}"
        try:
            user_id_raw = await self._redis.getdel(token_key)
        except RedisError as exc:
            raise ServiceUnavailableError(
                "Password reset service is temporarily unavailable."
            ) from exc

        if not user_id_raw:
            raise BadRequestError("Invalid or expired password reset token.")

        try:
            user_id = uuid.UUID(str(user_id_raw))
        except ValueError as exc:
            raise BadRequestError("Invalid password reset token.") from exc

        user = await self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise BadRequestError("Invalid password reset token.")

        await self._users.update_password(user, hash_password(new_password))
        await self._sessions.revoke_all_for_user(user.id, datetime.now(timezone.utc))
        await self._db.commit()
