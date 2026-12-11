"""Post, PostMedia, ProjectDetails, and ProjectSkill ORM models."""

from datetime import datetime, timezone
import enum
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.skill import Skill
    from app.models.user import User


class PostType(str, enum.Enum):
    """Supported post types."""

    TEXT = "TEXT"
    MEDIA = "MEDIA"
    PROJECT = "PROJECT"


class PostStatus(str, enum.Enum):
    """Publication lifecycle status of a post."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"


class MediaType(str, enum.Enum):
    """Media asset types (prepared for future VIDEO support)."""

    IMAGE = "IMAGE"


class Post(Base):
    """Developer post (text, media, or project showcase)."""

    __tablename__ = "posts"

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
    post_type: Mapped[PostType] = mapped_column(
        Enum(PostType, name="post_type", native_enum=False, length=16),
        nullable=False,
        index=True,
    )
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[PostStatus] = mapped_column(
        Enum(PostStatus, name="post_status", native_enum=False, length=16),
        default=PostStatus.PUBLISHED,
        server_default="PUBLISHED",
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        index=True,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        index=True,
    )

    author: Mapped["User"] = relationship(back_populates="posts")
    media_items: Mapped[list["PostMedia"]] = relationship(
        back_populates="post",
        order_by="PostMedia.position",
        cascade="all, delete-orphan",
    )
    project_details: Mapped["ProjectDetails | None"] = relationship(
        back_populates="post",
        uselist=False,
        cascade="all, delete-orphan",
    )


class PostMedia(Base):
    """Media metadata attached to a post (object storage keys, no binary blobs)."""

    __tablename__ = "post_media"
    __table_args__ = (
        UniqueConstraint(
            "post_id",
            "storage_key",
            name="uq_post_media_post_id_storage_key",
        ),
        CheckConstraint("file_size > 0", name="positive_file_size"),
        CheckConstraint("width > 0 AND height > 0", name="positive_dimensions"),
        CheckConstraint("position >= 0", name="non_negative_position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )
    media_type: Mapped[MediaType] = mapped_column(
        Enum(MediaType, name="media_type", native_enum=False, length=16),
        default=MediaType.IMAGE,
        server_default="IMAGE",
        nullable=False,
    )
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alt_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    post: Mapped["Post"] = relationship(back_populates="media_items")


class ProjectDetails(Base):
    """One-to-one project showcase metadata for PROJECT posts."""

    __tablename__ = "project_details"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    github_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    live_demo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    post: Mapped["Post"] = relationship(back_populates="project_details")
    technologies: Mapped[list["ProjectSkill"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )


class ProjectSkill(Base):
    """Normalized association between ProjectDetails and canonical Skill."""

    __tablename__ = "project_skills"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "skill_id",
            name="uq_project_skills_project_id_skill_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("project_details.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("skills.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    project: Mapped["ProjectDetails"] = relationship(back_populates="technologies")
    skill: Mapped["Skill"] = relationship()
