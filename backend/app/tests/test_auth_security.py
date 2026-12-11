"""Tests for Argon2id password security and JWT access token validation."""

from datetime import timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    """Verify Argon2id hashing and password verification."""
    hashed = hash_password("StrongPass1!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass1!", hashed) is True
    assert verify_password("WrongPass1!", hashed) is False


@pytest.mark.parametrize(
    "weak_password",
    [
        "Short1!",
        "alllowercase1!",
        "ALLUPPERCASE1!",
        "NoDigitsHere!",
        "NoSpecialChar1",
    ],
)
def test_password_strength_rejects_weak_passwords(weak_password: str) -> None:
    """Verify password policy rejects weak passwords."""
    with pytest.raises(ValueError):
        validate_password_strength(weak_password)


def test_access_token_validation_and_claims(test_settings: Settings) -> None:
    """Verify JWT access token contains required claims and decodes cleanly."""
    token = create_access_token("user-123", test_settings)
    payload = decode_access_token(token, test_settings)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"
    assert "iat" in payload
    assert "exp" in payload
    assert "jti" in payload


def test_expired_access_token_rejected(test_settings: Settings) -> None:
    """Verify expired JWT access tokens raise UnauthorizedError."""
    token = create_access_token(
        "user-123",
        test_settings,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, test_settings)


def test_malformed_access_token_rejected(test_settings: Settings) -> None:
    """Verify malformed JWT tokens raise UnauthorizedError."""
    with pytest.raises(UnauthorizedError):
        decode_access_token("not.a.valid.jwt", test_settings)


def test_wrong_token_type_rejected(test_settings: Settings) -> None:
    """Verify tokens with type != 'access' are rejected."""
    forged = jwt.encode(
        {
            "sub": "user-123",
            "iat": 9999999999,
            "exp": 9999999999,
            "jti": "abc",
            "type": "refresh",
        },
        test_settings.effective_jwt_secret,
        algorithm=test_settings.JWT_ALGORITHM,
    )
    with pytest.raises(UnauthorizedError, match="Invalid token type"):
        decode_access_token(forged, test_settings)
