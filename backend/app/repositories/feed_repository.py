"""Repository for personalized, chronological, and project feed queries."""

from datetime import datetime
import uuid

from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.post import Post, PostStatus, PostType, ProjectDetails, ProjectSkill
from app.models.skill import Skill
from app.models.social import Block, Follow, FollowStatus
from app.models.user import User
from app.services.feed_ranking import (
    FeedRankingWeights,
    build_for_you_score_expression,
)


def _feed_load_options() -> tuple[object, ...]:
    """Eager-load author profile, media items, and project technologies."""
    return (
        selectinload(Post.author).joinedload(User.profile),
        selectinload(Post.media_items),
        selectinload(Post.project_details)
        .selectinload(ProjectDetails.technologies)
        .joinedload(ProjectSkill.skill),
    )


def _not_blocked_clause(viewer_id: uuid.UUID) -> ColumnElement[bool]:
    """Exclude posts whose author has a bidirectional block with viewer_id."""
    blocked_either_way = exists(
        select(Block.id).where(
            or_(
                and_(Block.blocker_id == viewer_id, Block.blocked_id == Post.user_id),
                and_(Block.blocker_id == Post.user_id, Block.blocked_id == viewer_id),
            )
        )
    )
    return ~blocked_either_way


def _accepted_follow_exists(viewer_id: uuid.UUID) -> ColumnElement[bool]:
    """Return EXISTS clause for an ACCEPTED follow from viewer_id to Post.user_id."""
    return exists(
        select(Follow.id).where(
            Follow.follower_id == viewer_id,
            Follow.followed_id == Post.user_id,
            Follow.status == FollowStatus.ACCEPTED,
        )
    )


def _accessible_author_clause(viewer_id: uuid.UUID | None) -> ColumnElement[bool]:
    """Enforce active author, account privacy, and bidirectional blocks."""
    if viewer_id is None:
        return and_(User.is_active.is_(True), User.is_private.is_(False))

    privacy_ok = or_(
        Post.user_id == viewer_id,
        User.is_private.is_(False),
        _accepted_follow_exists(viewer_id),
    )
    return and_(
        User.is_active.is_(True),
        privacy_ok,
        _not_blocked_clause(viewer_id),
    )


class FeedRepository:
    """Encapsulates SQL queries for Following, Latest, Projects, and For You feeds."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_following_cursor(
        self,
        *,
        viewer_id: uuid.UUID,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Post]:
        """Fetch chronological posts from ACCEPTED follows and the viewer's own posts."""
        stmt = (
            select(Post)
            .join(User, Post.user_id == User.id)
            .options(*_feed_load_options())
            .where(
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                User.is_active.is_(True),
                _not_blocked_clause(viewer_id),
                or_(Post.user_id == viewer_id, _accepted_follow_exists(viewer_id)),
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Post.created_at < cursor_created_at,
                    and_(Post.created_at == cursor_created_at, Post.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_latest_cursor(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Post]:
        """Fetch recent accessible published posts sorted chronologically."""
        stmt = (
            select(Post)
            .join(User, Post.user_id == User.id)
            .options(*_feed_load_options())
            .where(
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                _accessible_author_clause(viewer_id),
            )
        )
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Post.created_at < cursor_created_at,
                    and_(Post.created_at == cursor_created_at, Post.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_projects_cursor(
        self,
        *,
        viewer_id: uuid.UUID | None,
        skill_normalized: str | None,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Post]:
        """Fetch accessible published PROJECT posts, optionally filtered by skill."""
        stmt = (
            select(Post)
            .join(User, Post.user_id == User.id)
            .options(*_feed_load_options())
            .where(
                Post.post_type == PostType.PROJECT,
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                _accessible_author_clause(viewer_id),
            )
        )
        if skill_normalized is not None:
            has_skill = exists(
                select(ProjectSkill.id)
                .join(ProjectDetails, ProjectSkill.project_id == ProjectDetails.id)
                .join(Skill, ProjectSkill.skill_id == Skill.id)
                .where(
                    ProjectDetails.post_id == Post.id,
                    Skill.normalized_name == skill_normalized,
                )
            )
            stmt = stmt.where(has_skill)

        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Post.created_at < cursor_created_at,
                    and_(Post.created_at == cursor_created_at, Post.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_you_cursor(
        self,
        *,
        viewer_id: uuid.UUID,
        now: datetime,
        weights: FeedRankingWeights,
        limit: int,
        cursor_score: int | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[tuple[Post, int]]:
        """Fetch discovery posts outside viewer's following list, ranked in SQL."""
        score_expr = build_for_you_score_expression(
            viewer_id=viewer_id,
            now=now,
            weights=weights,
        ).label("relevance_score")

        stmt = (
            select(Post, score_expr)
            .join(User, Post.user_id == User.id)
            .options(*_feed_load_options())
            .where(
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                User.is_active.is_(True),
                User.is_private.is_(False),
                Post.user_id != viewer_id,
                ~_accepted_follow_exists(viewer_id),
                _not_blocked_clause(viewer_id),
            )
        )
        if (
            cursor_score is not None
            and cursor_created_at is not None
            and cursor_id is not None
        ):
            stmt = stmt.where(
                or_(
                    score_expr < cursor_score,
                    and_(
                        score_expr == cursor_score,
                        Post.created_at < cursor_created_at,
                    ),
                    and_(
                        score_expr == cursor_score,
                        Post.created_at == cursor_created_at,
                        Post.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            score_expr.desc(),
            Post.created_at.desc(),
            Post.id.desc(),
        ).limit(limit + 1)

        result = await self._session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]
