"""Repository for deterministic Explore discovery queries."""

from datetime import datetime, timedelta
import uuid

from sqlalchemy import and_, case, exists, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.interaction import Comment, PostLike
from app.models.post import Post, PostStatus, PostType, ProjectDetails, ProjectSkill
from app.models.skill import UserSkill
from app.models.social import Block, Follow, FollowStatus
from app.models.user import User


def _post_load_options() -> tuple[object, ...]:
    return (
        selectinload(Post.author).joinedload(User.profile),
        selectinload(Post.media_items),
        selectinload(Post.project_details)
        .selectinload(ProjectDetails.technologies)
        .joinedload(ProjectSkill.skill),
    )


def _not_blocked_clause(
    viewer_id: uuid.UUID,
    target_col: object,
) -> object:
    return ~exists(
        select(Block.id).where(
            or_(
                and_(Block.blocker_id == viewer_id, Block.blocked_id == target_col),
                and_(Block.blocker_id == target_col, Block.blocked_id == viewer_id),
            )
        )
    )


class ExploreRepository:
    """Deterministic discovery queries for developers, posts, and projects."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def explore_developers_cursor(
        self,
        *,
        viewer_id: uuid.UUID | None,
        now: datetime,
        limit: int,
        cursor_score: int | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[tuple[User, int]]:
        """Discover active public developers ranked by activity, followers, and shared skills."""
        followers_sq = (
            select(func.count(Follow.id))
            .where(Follow.followed_id == User.id, Follow.status == FollowStatus.ACCEPTED)
            .correlate(User)
            .scalar_subquery()
        )
        recent_posts_sq = (
            select(func.count(Post.id))
            .where(
                Post.user_id == User.id,
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                Post.created_at >= now - timedelta(days=30),
            )
            .correlate(User)
            .scalar_subquery()
        )
        score_expr = (followers_sq * literal(3)) + (recent_posts_sq * literal(5))

        if viewer_id is not None:
            viewer_skills = select(UserSkill.skill_id).where(UserSkill.user_id == viewer_id)
            shared_skills_sq = (
                select(func.count(UserSkill.id))
                .where(UserSkill.user_id == User.id, UserSkill.skill_id.in_(viewer_skills))
                .correlate(User)
                .scalar_subquery()
            )
            score_expr = score_expr + (shared_skills_sq * literal(10))

        score_col = score_expr.label("explore_score")
        stmt = (
            select(User, score_col)
            .options(joinedload(User.profile))
            .where(User.is_active.is_(True), User.is_private.is_(False))
        )
        if viewer_id is not None:
            stmt = stmt.where(
                User.id != viewer_id,
                _not_blocked_clause(viewer_id, User.id),
            )
        if (
            cursor_score is not None
            and cursor_created_at is not None
            and cursor_id is not None
        ):
            stmt = stmt.where(
                or_(
                    score_col < cursor_score,
                    and_(score_col == cursor_score, User.created_at < cursor_created_at),
                    and_(
                        score_col == cursor_score,
                        User.created_at == cursor_created_at,
                        User.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            score_col.desc(), User.created_at.desc(), User.id.desc()
        ).limit(limit + 1)
        result = await self._session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]

    async def explore_posts_cursor(
        self,
        *,
        viewer_id: uuid.UUID | None,
        now: datetime,
        post_type: PostType | None = None,
        limit: int = 20,
        cursor_score: int | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[tuple[Post, int]]:
        """Discover accessible published posts or projects ranked deterministically."""
        recency = case(
            (Post.created_at >= now - timedelta(hours=24), literal(30)),
            (Post.created_at >= now - timedelta(days=7), literal(15)),
            else_=literal(0),
        )
        likes_sq = (
            select(func.count(PostLike.id))
            .where(PostLike.post_id == Post.id)
            .correlate(Post)
            .scalar_subquery()
        )
        comments_sq = (
            select(func.count(Comment.id))
            .where(Comment.post_id == Post.id, Comment.deleted_at.is_(None))
            .correlate(Post)
            .scalar_subquery()
        )
        score_expr = recency + (likes_sq * literal(3)) + (comments_sq * literal(5))

        if viewer_id is not None:
            viewer_skills = select(UserSkill.skill_id).where(UserSkill.user_id == viewer_id)
            shared_sq = (
                select(func.count(ProjectSkill.id))
                .join(ProjectDetails, ProjectSkill.project_id == ProjectDetails.id)
                .where(
                    ProjectDetails.post_id == Post.id,
                    ProjectSkill.skill_id.in_(viewer_skills),
                )
                .correlate(Post)
                .scalar_subquery()
            )
            score_expr = score_expr + (shared_sq * literal(15))

        score_col = score_expr.label("explore_score")
        stmt = (
            select(Post, score_col)
            .join(User, Post.user_id == User.id)
            .options(*_post_load_options())
            .where(
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                User.is_active.is_(True),
                User.is_private.is_(False),
            )
        )
        if post_type is not None:
            stmt = stmt.where(Post.post_type == post_type)
        if viewer_id is not None:
            stmt = stmt.where(_not_blocked_clause(viewer_id, Post.user_id))
        if (
            cursor_score is not None
            and cursor_created_at is not None
            and cursor_id is not None
        ):
            stmt = stmt.where(
                or_(
                    score_col < cursor_score,
                    and_(score_col == cursor_score, Post.created_at < cursor_created_at),
                    and_(
                        score_col == cursor_score,
                        Post.created_at == cursor_created_at,
                        Post.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            score_col.desc(), Post.created_at.desc(), Post.id.desc()
        ).limit(limit + 1)
        result = await self._session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]
