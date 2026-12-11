"""SearchHistory ORM model."""

from datetime import datetime, timezone
import enum
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.user import User


class SearchType(str, enum.Enum):
    """Supported search categories for search history."""

    ALL = "ALL"
    DEVELOPERS = "DEVELOPERS"
    POSTS = "POSTS"
    PROJECTS = "PROJECTS"
    TECHNOLOGIES = "TECHNOLOGIES"


class SearchHistory(Base):
    """Private search history entry owned by a user."""

    __tablename__ = "search_history"
    __table_args__ = (
        Index("ix_search_history_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    query: Mapped[str] = mapped_column(String(200), nullable=False)
    search_type: Mapped[SearchType] = mapped_column(
        Enum(SearchType, name="search_type", native_enum=False, length=20),
        default=SearchType.ALL,
        server_default="ALL",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship()
