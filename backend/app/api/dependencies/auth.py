"""Authentication FastAPI dependencies."""

from hmac import compare_digest
import uuid

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.infrastructure.database import get_db_session
from app.infrastructure.email import EmailSender, get_email_sender
from app.infrastructure.redis import get_redis_client
from app.models.user import User
from app.repositories.refresh_session_repository import RefreshSessionRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService

_BEARER_SCHEME = HTTPBearer(auto_error=False)


def get_auth_service(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session),
    redis_client: Redis = Depends(get_redis_client),
    email_sender: EmailSender = Depends(get_email_sender),
) -> AuthService:
    """Wire AuthService with its repositories and infrastructure dependencies."""
    settings: Settings = request.app.state.settings
    return AuthService(
        db_session=db_session,
        user_repo=UserRepository(db_session),
        session_repo=RefreshSessionRepository(db_session),
        redis_client=redis_client,
        email_sender=email_sender,
        settings=settings,
    )


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    db_session: AsyncSession = Depends(get_db_session),
) -> User:
    """Validate Bearer JWT access token and return the corresponding User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing or invalid authorization credentials.")

    settings: Settings = request.app.state.settings
    payload = decode_access_token(credentials.credentials, settings)

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid access token subject.") from exc

    user = await UserRepository(db_session).get_by_id(user_id)
    if user is None:
        raise UnauthorizedError("Authenticated user no longer exists.")
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Ensure the authenticated user account is active."""
    if not current_user.is_active:
        raise ForbiddenError("Account is inactive.")
    return current_user


async def get_current_verified_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Ensure the authenticated active user has verified their email."""
    if not current_user.is_verified:
        raise ForbiddenError("Email verification is required.")
    return current_user


async def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
    db_session: AsyncSession = Depends(get_db_session),
) -> User | None:
    """Return the authenticated User if a Bearer token is provided, else None."""
    if credentials is None:
        return None
    return await get_current_user(request, credentials, db_session)


def require_csrf_token(request: Request) -> None:
    """Enforce double-submit CSRF validation for cookie-authenticated endpoints."""
    settings: Settings = request.app.state.settings
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or not compare_digest(cookie_token, header_token):
        raise ForbiddenError("CSRF validation failed.")
