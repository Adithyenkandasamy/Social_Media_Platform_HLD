"""Tests for asynchronous PostgreSQL engine, session lifecycle, and Base model."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.infrastructure.database import (
    check_database_health,
    create_db_engine,
    create_session_factory,
    dispose_db_engine,
    get_db_session,
)
from app.models import Base


def test_base_model_has_naming_conventions() -> None:
    """Verify DeclarativeBase registers explicit constraint naming conventions."""
    assert "fk" in Base.metadata.naming_convention
    assert "uq" in Base.metadata.naming_convention
    assert "ix" in Base.metadata.naming_convention
    assert "pk" in Base.metadata.naming_convention


async def test_engine_and_session_factory_initialization(
    test_settings: Settings,
) -> None:
    """Verify asyncpg engine and sessionmaker are configured from settings."""
    engine = create_db_engine(test_settings)
    try:
        assert isinstance(engine, AsyncEngine)
        assert engine.pool._pre_ping is True  # noqa: SLF001
        factory = create_session_factory(engine)
        assert factory.kw["expire_on_commit"] is False
    finally:
        await dispose_db_engine(engine)


async def test_check_database_health_success_and_failure() -> None:
    """Verify check_database_health returns True on SELECT 1 and False on error."""
    mock_conn = AsyncMock()
    mock_connect_cm = AsyncMock()
    mock_connect_cm.__aenter__.return_value = mock_conn
    mock_connect_cm.__aexit__.return_value = False

    healthy_engine = MagicMock(spec=AsyncEngine)
    healthy_engine.connect.return_value = mock_connect_cm
    assert await check_database_health(healthy_engine) is True
    mock_conn.execute.assert_awaited_once()

    failing_engine = MagicMock(spec=AsyncEngine)
    failing_engine.connect.side_effect = SQLAlchemyError("connection refused")
    assert await check_database_health(failing_engine) is False


async def test_get_db_session_closes_and_rolls_back_on_error() -> None:
    """Verify get_db_session closes on normal exit and rolls back on error."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = False

    session_factory = MagicMock(return_value=mock_cm)
    fake_request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(db_session_factory=session_factory))
    )

    # Normal flow: yields session, closes without rollback or auto-commit
    gen = get_db_session(fake_request)  # type: ignore[arg-type]
    session = await anext(gen)
    assert session is mock_session
    with pytest.raises(StopAsyncIteration):
        await anext(gen)
    mock_session.commit.assert_not_awaited()
    mock_session.rollback.assert_not_awaited()
    mock_session.close.assert_awaited_once()

    # Error flow: rolls back and closes
    mock_session.reset_mock()
    gen_err = get_db_session(fake_request)  # type: ignore[arg-type]
    await anext(gen_err)
    with pytest.raises(RuntimeError, match="boom"):
        await gen_err.athrow(RuntimeError("boom"))
    mock_session.rollback.assert_awaited_once()
    mock_session.close.assert_awaited_once()


async def test_get_db_session_raises_when_uninitialized() -> None:
    """Verify get_db_session raises ServiceUnavailableError if factory is missing."""
    fake_request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(db_session_factory=None))
    )
    gen = get_db_session(fake_request)  # type: ignore[arg-type]
    with pytest.raises(ServiceUnavailableError):
        await anext(gen)
