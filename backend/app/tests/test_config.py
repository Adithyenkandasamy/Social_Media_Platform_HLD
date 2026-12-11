"""Tests for centralized Pydantic Settings configuration."""

from pydantic import ValidationError
import pytest

from app.core.config import Settings


def test_default_development_settings() -> None:
    """Verify safe development defaults when no overrides are given."""
    settings = Settings(_env_file=None)
    assert settings.ENVIRONMENT == "development"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.CORS_ORIGINS == ["http://localhost:3000"]
    assert settings.DEBUG is False


def test_cors_origins_parses_comma_separated_string() -> None:
    """Verify comma-separated CORS_ORIGINS env string parses cleanly."""
    settings = Settings(
        _env_file=None,
        CORS_ORIGINS="http://localhost:3000, https://app.example.com",
    )
    assert settings.CORS_ORIGINS == ["http://localhost:3000", "https://app.example.com"]


def test_api_prefix_validation() -> None:
    """Verify API_V1_PREFIX must begin with '/' and strips trailing slash."""
    settings = Settings(_env_file=None, API_V1_PREFIX="/api/v1/")
    assert settings.API_V1_PREFIX == "/api/v1"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, API_V1_PREFIX="api/v1")


def test_production_rejects_debug_mode() -> None:
    """Verify DEBUG=True is rejected in production."""
    with pytest.raises(ValidationError, match="DEBUG must be False"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=True,
            CORS_ORIGINS=["https://example.com"],
            JWT_SECRET_KEY="a" * 32,
            POSTGRES_PASSWORD="strong_prod_pg_password_123",
            REDIS_PASSWORD="strong_prod_redis_password_123",
        )


def test_production_rejects_wildcard_cors() -> None:
    """Verify wildcard CORS is rejected in production."""
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            CORS_ORIGINS=["*"],
            JWT_SECRET_KEY="a" * 32,
            POSTGRES_PASSWORD="strong_prod_pg_password_123",
            REDIS_PASSWORD="strong_prod_redis_password_123",
        )


def test_production_rejects_placeholder_or_short_jwt_secret() -> None:
    """Verify weak or placeholder JWT secrets are rejected in production."""
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            CORS_ORIGINS=["https://example.com"],
            JWT_SECRET_KEY="replace_with_a_secure_random_secret_key",
            POSTGRES_PASSWORD="strong_prod_pg_password_123",
            REDIS_PASSWORD="strong_prod_redis_password_123",
        )


def test_secrets_are_masked_in_repr() -> None:
    """Verify sensitive fields are wrapped in SecretStr and not leaked."""
    settings = Settings(
        _env_file=None,
        JWT_SECRET_KEY="super-secret-jwt-value-for-test-only",
        POSTGRES_PASSWORD="super-secret-pg-password",
    )
    rendered = repr(settings)
    assert "super-secret-jwt-value-for-test-only" not in rendered
    assert "super-secret-pg-password" not in rendered
