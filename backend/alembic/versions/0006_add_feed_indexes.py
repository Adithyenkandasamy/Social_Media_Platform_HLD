"""Add composite indexes on posts for feed queries.

Revision ID: 0006_feed_indexes
Revises: 0005_likes_comments
Create Date: 2026-12-11 16:12:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_feed_indexes"
down_revision: str | Sequence[str] | None = "0005_likes_comments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create composite indexes supporting chronological, user, and project feeds."""
    op.create_index(
        "ix_posts_feed_published_created",
        "posts",
        ["status", "deleted_at", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_posts_user_published_created",
        "posts",
        ["user_id", "status", "deleted_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_posts_type_published_created",
        "posts",
        ["post_type", "status", "deleted_at", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop composite feed indexes."""
    op.drop_index("ix_posts_type_published_created", table_name="posts")
    op.drop_index("ix_posts_user_published_created", table_name="posts")
    op.drop_index("ix_posts_feed_published_created", table_name="posts")
