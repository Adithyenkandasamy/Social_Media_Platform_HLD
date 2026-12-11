"""Create search_history table, pg_trgm extension, and PostgreSQL GIN indexes.

Revision ID: 0007_search_explore
Revises: 0006_feed_indexes
Create Date: 2026-12-11 16:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_search_explore"
down_revision: str | Sequence[str] | None = "0006_feed_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create search_history and PostgreSQL FTS/trigram GIN indexes."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "search_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("query", sa.String(length=200), nullable=False),
        sa.Column(
            "search_type",
            sa.String(length=20),
            server_default="ALL",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "search_type IN ('ALL', 'DEVELOPERS', 'POSTS', 'PROJECTS', 'TECHNOLOGIES')",
            name=op.f("ck_search_history_search_type"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_search_history_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_history")),
    )
    op.create_index(
        op.f("ix_search_history_user_id"),
        "search_history",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_search_history_user_id_created_at",
        "search_history",
        ["user_id", "created_at"],
        unique=False,
    )

    # PostgreSQL GIN trigram & full-text search indexes
    op.execute(
        "CREATE INDEX ix_users_username_trgm ON users USING gin (username gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_developer_profiles_full_name_trgm "
        "ON developer_profiles USING gin (full_name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_developer_profiles_fts ON developer_profiles "
        "USING gin (to_tsvector('english', coalesce(full_name, '') || ' ' || "
        "coalesce(headline, '') || ' ' || coalesce(bio, '')))"
    )
    op.execute(
        "CREATE INDEX ix_skills_normalized_name_trgm "
        "ON skills USING gin (normalized_name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_posts_content_fts ON posts "
        "USING gin (to_tsvector('english', coalesce(content, '')))"
    )
    op.execute(
        "CREATE INDEX ix_project_details_fts ON project_details "
        "USING gin (to_tsvector('english', coalesce(title, '') || ' ' || "
        "coalesce(description, '')))"
    )


def downgrade() -> None:
    """Drop GIN indexes and search_history table."""
    op.execute("DROP INDEX IF EXISTS ix_project_details_fts")
    op.execute("DROP INDEX IF EXISTS ix_posts_content_fts")
    op.execute("DROP INDEX IF EXISTS ix_skills_normalized_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_developer_profiles_fts")
    op.execute("DROP INDEX IF EXISTS ix_developer_profiles_full_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_users_username_trgm")

    op.drop_index("ix_search_history_user_id_created_at", table_name="search_history")
    op.drop_index(op.f("ix_search_history_user_id"), table_name="search_history")
    op.drop_table("search_history")
