"""Authentication and session management API routes."""

import uuid

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies.auth import (
    get_auth_service,
    get_current_verified_user,
    require_csrf_token,
)
from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import generate_opaque_token
from app.infrastructure.rate_limit import get_client_ip, rate_limit
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    SessionInfo,
    SessionListResponse,
    TokenResponse,
    UserPublic,
    VerifyEmailRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response,
    *,
    refresh_token: str,
    settings: Settings,
) -> None:
    """Set HttpOnly refresh token cookie and readable double-submit CSRF cookie."""
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        secure=settings.effective_cookie_secure,
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=generate_opaque_token(24),
        max_age=max_age,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        secure=settings.effective_cookie_secure,
        httponly=False,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Clear refresh token and CSRF cookies."""
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(
            rate_limit(
                "register",
                limit_attr="RATE_LIMIT_REGISTER_LIMIT",
                window_attr="RATE_LIMIT_REGISTER_WINDOW",
            )
        )
    ],
)
async def register(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """Register a new developer account and send an email verification token."""
    user = await auth_service.register(
        email=payload.email,
        username=payload.username,
        password=payload.password,
    )
    return RegisterResponse(
        user=UserPublic.model_validate(user),
        message="Registration successful. Please verify your email address.",
    )


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "verify_email",
                limit_attr="RATE_LIMIT_VERIFY_EMAIL_LIMIT",
                window_attr="RATE_LIMIT_VERIFY_EMAIL_WINDOW",
            )
        )
    ],
)
async def verify_email(
    payload: VerifyEmailRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Verify a user's email address with a single-use token."""
    msg = await auth_service.verify_email(token=payload.token)
    return MessageResponse(message=msg)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "login",
                limit_attr="RATE_LIMIT_LOGIN_LIMIT",
                window_attr="RATE_LIMIT_LOGIN_WINDOW",
            )
        )
    ],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Authenticate credentials and return access token + HttpOnly refresh cookie."""
    settings: Settings = request.app.state.settings
    tokens = await auth_service.login(
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
        ip_address=get_client_ip(request, settings),
    )
    _set_auth_cookies(response, refresh_token=tokens.refresh_token, settings=settings)
    return TokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_token)],
)
async def refresh_tokens(
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Rotate HttpOnly refresh token cookie and issue a fresh access token."""
    settings: Settings = request.app.state.settings
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise UnauthorizedError("Missing refresh token.")

    tokens = await auth_service.refresh(
        raw_refresh_token=raw_refresh,
        user_agent=request.headers.get("user-agent"),
        ip_address=get_client_ip(request, settings),
    )
    _set_auth_cookies(response, refresh_token=tokens.refresh_token, settings=settings)
    return TokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_token)],
)
async def logout(
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Revoke the current refresh session and clear authentication cookies."""
    settings: Settings = request.app.state.settings
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    await auth_service.logout(raw_refresh_token=raw_refresh)
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Logged out successfully.")


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
async def logout_all(
    response: Response,
    request: Request,
    current_user: User = Depends(get_current_verified_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Revoke all active refresh sessions for the authenticated user."""
    settings: Settings = request.app.state.settings
    await auth_service.logout_all(user_id=current_user.id)
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="All active sessions have been revoked.")


@router.get(
    "/sessions",
    response_model=SessionListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_sessions(
    current_user: User = Depends(get_current_verified_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> SessionListResponse:
    """List active refresh sessions for the authenticated user."""
    sessions = await auth_service.list_sessions(user_id=current_user.id)
    return SessionListResponse(
        sessions=[SessionInfo.model_validate(s) for s in sessions]
    )


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
async def revoke_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Revoke an individual refresh session owned by the authenticated user."""
    await auth_service.revoke_session(user_id=current_user.id, session_id=session_id)
    return MessageResponse(message="Session revoked successfully.")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "forgot_password",
                limit_attr="RATE_LIMIT_FORGOT_PASSWORD_LIMIT",
                window_attr="RATE_LIMIT_FORGOT_PASSWORD_WINDOW",
            )
        )
    ],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Initiate password reset using a generic non-enumerating response."""
    await auth_service.forgot_password(email=payload.email)
    return MessageResponse(
        message="If an active account with that email exists, a password reset link has been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(
            rate_limit(
                "reset_password",
                limit_attr="RATE_LIMIT_RESET_PASSWORD_LIMIT",
                window_attr="RATE_LIMIT_RESET_PASSWORD_WINDOW",
            )
        )
    ],
)
async def reset_password(
    payload: ResetPasswordRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> MessageResponse:
    """Reset password with a single-use token and invalidate all active sessions."""
    await auth_service.reset_password(
        token=payload.token,
        new_password=payload.new_password,
    )
    return MessageResponse(message="Password has been reset successfully.")
