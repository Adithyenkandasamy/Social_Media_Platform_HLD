"""Create posts, post_media, project_details, and project_skills tables.

Revision ID: 0003_posts_media
Revises: 0002_profile_tables
Create Date: 2026-12-11 15:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_posts_media"
down_revision: str | Sequence[str] | None = "0002_profile_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create posts, post_media, project_details, and project_skills tables."""
    op.create_table(
        "posts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("post_type", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="PUBLISHED",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "post_type IN ('TEXT', 'MEDIA', 'PROJECT')",
            name=op.f("ck_posts_post_type"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED')",
            name=op.f("ck_posts_post_status"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_posts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_posts")),
    )
    op.create_index(op.f("ix_posts_created_at"), "posts", ["created_at"], unique=False)
    op.create_index(op.f("ix_posts_deleted_at"), "posts", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_posts_post_type"), "posts", ["post_type"], unique=False)
    op.create_index(op.f("ix_posts_status"), "posts", ["status"], unique=False)
    op.create_index(op.f("ix_posts_user_id"), "posts", ["user_id"], unique=False)

    op.create_table(
        "post_media",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("post_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column(
            "media_type",
            sa.String(length=16),
            server_default="IMAGE",
            nullable=False,
        ),
        sa.Column("mime_type", sa.String(length=64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("alt_text", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("file_size > 0", name=op.f("ck_post_media_positive_file_size")),
        sa.CheckConstraint(
            "width > 0 AND height > 0",
            name=op.f("ck_post_media_positive_dimensions"),
        ),
        sa.CheckConstraint(
            "position >= 0",
            name=op.f("ck_post_media_non_negative_position"),
        ),
        sa.CheckConstraint(
            "media_type IN ('IMAGE')",
            name=op.f("ck_post_media_media_type"),
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_post_media_post_id_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_post_media")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_post_media_storage_key")),
        sa.UniqueConstraint(
            "post_id",
            "storage_key",
            name="uq_post_media_post_id_storage_key",
        ),
    )
    op.create_index(op.f("ix_post_media_post_id"), "post_media", ["post_id"], unique=False)

    op.create_table(
        "project_details",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("post_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("github_url", sa.String(length=500), nullable=True),
        sa.Column("live_demo_url", sa.String(length=500), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            name=op.f("fk_project_details_post_id_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_details")),
    )
    op.create_index(
        op.f("ix_project_details_post_id"),
        "project_details",
        ["post_id"],
        unique=True,
    )

    op.create_table(
        "project_skills",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project_details.id"],
            name=op.f("fk_project_skills_project_id_project_details"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["skill_id"],
            ["skills.id"],
            name=op.f("fk_project_skills_skill_id_skills"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_skills")),
        sa.UniqueConstraint(
            "project_id",
            "skill_id",
            name="uq_project_skills_project_id_skill_id",
        ),
    )
    op.create_index(
        op.f("ix_project_skills_project_id"),
        "project_skills",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_project_skills_skill_id"),
        "project_skills",
        ["skill_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop project_skills, project_details, post_media, and posts tables."""
    op.drop_index(op.f("ix_project_skills_skill_id"), table_name="project_skills")
    op.drop_index(op.f("ix_project_skills_project_id"), table_name="project_skills")
    op.drop_table("project_skills")

    op.drop_index(op.f("ix_project_details_post_id"), table_name="project_details")
    op.drop_table("project_details")

    op.drop_index(op.f("ix_post_media_post_id"), table_name="post_media")
    op.drop_table("post_media")

    op.drop_index(op.f("ix_posts_user_id"), table_name="posts")
    op.drop_index(op.f("ix_posts_status"), table_name="posts")
    op.drop_index(op.f("ix_posts_post_type"), table_name="posts")
    op.drop_index(op.f("ix_posts_deleted_at"), table_name="posts")
    op.drop_index(op.f("ix_posts_created_at"), table_name="posts")
    op.drop_table("posts")
