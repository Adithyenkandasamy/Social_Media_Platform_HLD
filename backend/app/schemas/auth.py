"""Pydantic v2 request and response schemas for authentication."""

from datetime import datetime
import re
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import validate_password_strength

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,32}$")


class RegisterRequest(BaseModel):
    """Payload for new user registration."""

    email: EmailStr
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """Normalize email to lowercase stripped form."""
        return str(value).strip().lower()

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Enforce alphanumeric/underscore username rules."""
        cleaned = value.strip()
        if not _USERNAME_RE.match(cleaned):
            raise ValueError(
                "Username must be 3-32 characters using letters, numbers, or underscores."
            )
        return cleaned.lower()

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """Validate password complexity requirements."""
        return validate_password_strength(value)


class UserPublic(BaseModel):
    """Public-safe user representation (never includes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    username: str
    is_verified: bool
    is_active: bool
    created_at: datetime


class RegisterResponse(BaseModel):
    """Response returned upon successful registration."""

    user: UserPublic
    message: str


class VerifyEmailRequest(BaseModel):
    """Payload for email verification."""

    token: str = Field(min_length=16, max_length=512)


class LoginRequest(BaseModel):
    """Payload for email/password login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """Normalize email to lowercase stripped form."""
        return str(value).strip().lower()


class TokenResponse(BaseModel):
    """Access token response (refresh token is transported via HttpOnly cookie)."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class SessionInfo(BaseModel):
    """Metadata for an active refresh session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    family_id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    user_agent: str | None = None
    ip_address: str | None = None


class SessionListResponse(BaseModel):
    """List of active sessions for the authenticated user."""

    sessions: list[SessionInfo]


class ForgotPasswordRequest(BaseModel):
    """Payload for initiating a password reset."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        """Normalize email to lowercase stripped form."""
        return str(value).strip().lower()


class ResetPasswordRequest(BaseModel):
    """Payload for completing a password reset."""

    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, value: str) -> str:
        """Validate new password complexity requirements."""
        return validate_password_strength(value)


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str
