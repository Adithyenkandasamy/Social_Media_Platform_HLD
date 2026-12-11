"""Repositories for PostgreSQL search (FTS + pg_trgm) and search history."""

from datetime import datetime
import uuid

from sqlalchemy import (
    ColumnElement,
    and_,
    case,
    delete,
    exists,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.interaction import Comment, PostLike
from app.models.post import Post, PostStatus, PostType, ProjectDetails, ProjectSkill
from app.models.profile import DeveloperProfile
from app.models.search import SearchHistory, SearchType
from app.models.skill import Skill, UserSkill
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


def _not_blocked_user_clause(
    viewer_id: uuid.UUID,
    target_user_col: object,
) -> ColumnElement[bool]:
    blocked = exists(
        select(Block.id).where(
            or_(
                and_(Block.blocker_id == viewer_id, Block.blocked_id == target_user_col),
                and_(Block.blocker_id == target_user_col, Block.blocked_id == viewer_id),
            )
        )
    )
    return ~blocked


def _accessible_user_clause(viewer_id: uuid.UUID | None) -> ColumnElement[bool]:
    if viewer_id is None:
        return and_(User.is_active.is_(True), User.is_private.is_(False))
    accepted_follow = exists(
        select(Follow.id).where(
            Follow.follower_id == viewer_id,
            Follow.followed_id == User.id,
            Follow.status == FollowStatus.ACCEPTED,
        )
    )
    return and_(
        User.is_active.is_(True),
        _not_blocked_user_clause(viewer_id, User.id),
        or_(
            User.id == viewer_id,
            User.is_private.is_(False),
            accepted_follow,
        ),
    )


class SearchRepository:
    """Encapsulates developer, post, project, and technology search queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def _is_postgres(self) -> bool:
        bind = self._session.get_bind()
        return bind is not None and bind.dialect.name == "postgresql"

    async def search_developers_cursor(
        self,
        *,
        query: str,
        viewer_id: uuid.UUID | None,
        limit: int,
        cursor_score: int | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[tuple[User, int]]:
        """Search active accessible developers across username, profile, and skills."""
        q_norm = query.strip().lower()
        q_like = f"%{q_norm}%"

        has_matching_skill = exists(
            select(UserSkill.id)
            .join(Skill, UserSkill.skill_id == Skill.id)
            .where(
                UserSkill.user_id == User.id,
                or_(
                    Skill.normalized_name.ilike(q_like),
                    Skill.name.ilike(q_like),
                ),
            )
        )

        if self._is_postgres:
            ts_vec = func.to_tsvector(
                "english",
                func.coalesce(DeveloperProfile.full_name, "")
                + " "
                + func.coalesce(DeveloperProfile.headline, "")
                + " "
                + func.coalesce(DeveloperProfile.bio, ""),
            )
            ts_q = func.plainto_tsquery("english", query.strip())
            match_clause = or_(
                func.similarity(User.username, q_norm) >= 0.2,
                User.username.ilike(q_like),
                func.similarity(func.coalesce(DeveloperProfile.full_name, ""), q_norm) >= 0.2,
                ts_vec.op("@@")(ts_q),
                has_matching_skill,
            )
        else:
            match_clause = or_(
                User.username.ilike(q_like),
                DeveloperProfile.full_name.ilike(q_like),
                DeveloperProfile.headline.ilike(q_like),
                DeveloperProfile.bio.ilike(q_like),
                has_matching_skill,
            )

        score_expr = (
            case((User.username == q_norm, literal(100)), else_=literal(0))
            + case((User.username.ilike(f"{q_norm}%"), literal(40)), else_=literal(0))
            + case((User.username.ilike(q_like), literal(20)), else_=literal(0))
            + case((DeveloperProfile.full_name.ilike(q_like), literal(25)), else_=literal(0))
            + case((DeveloperProfile.headline.ilike(q_like), literal(15)), else_=literal(0))
            + case((has_matching_skill, literal(20)), else_=literal(0))
        ).label("relevance_score")

        stmt = (
            select(User, score_expr)
            .outerjoin(DeveloperProfile, DeveloperProfile.user_id == User.id)
            .options(joinedload(User.profile))
            .where(_accessible_user_clause(viewer_id), match_clause)
        )
        if (
            cursor_score is not None
            and cursor_created_at is not None
            and cursor_id is not None
        ):
            stmt = stmt.where(
                or_(
                    score_expr < cursor_score,
                    and_(score_expr == cursor_score, User.created_at < cursor_created_at),
                    and_(
                        score_expr == cursor_score,
                        User.created_at == cursor_created_at,
                        User.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            score_expr.desc(), User.created_at.desc(), User.id.desc()
        ).limit(limit + 1)
        result = await self._session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]

    async def search_posts_cursor(
        self,
        *,
        query: str,
        viewer_id: uuid.UUID | None,
        post_type: PostType | None,
        date_from: datetime | None,
        date_to: datetime | None,
        sort: str,
        limit: int,
        cursor_score: int | None = None,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[tuple[Post, int]]:
        """Search accessible published posts by content, project info, and technologies."""
        q_norm = query.strip().lower()
        q_like = f"%{q_norm}%"

        has_matching_tech = exists(
            select(ProjectSkill.id)
            .join(ProjectDetails, ProjectSkill.project_id == ProjectDetails.id)
            .join(Skill, ProjectSkill.skill_id == Skill.id)
            .where(
                ProjectDetails.post_id == Post.id,
                Skill.normalized_name.ilike(q_like),
            )
        )

        if self._is_postgres:
            content_fts = func.to_tsvector("english", func.coalesce(Post.content, ""))
            proj_fts = func.to_tsvector(
                "english",
                func.coalesce(ProjectDetails.title, "")
                + " "
                + func.coalesce(ProjectDetails.description, ""),
            )
            ts_q = func.plainto_tsquery("english", query.strip())
            match_clause = or_(
                content_fts.op("@@")(ts_q),
                proj_fts.op("@@")(ts_q),
                Post.content.ilike(q_like),
                ProjectDetails.title.ilike(q_like),
                has_matching_tech,
            )
        else:
            match_clause = or_(
                Post.content.ilike(q_like),
                ProjectDetails.title.ilike(q_like),
                ProjectDetails.description.ilike(q_like),
                has_matching_tech,
            )

        like_count_sq = (
            select(func.count(PostLike.id))
            .where(PostLike.post_id == Post.id)
            .correlate(Post)
            .scalar_subquery()
        )
        comment_count_sq = (
            select(func.count(Comment.id))
            .where(Comment.post_id == Post.id, Comment.deleted_at.is_(None))
            .correlate(Post)
            .scalar_subquery()
        )
        score_expr = (
            case((ProjectDetails.title.ilike(q_like), literal(40)), else_=literal(0))
            + case((Post.content.ilike(q_like), literal(25)), else_=literal(0))
            + case((has_matching_tech, literal(30)), else_=literal(0))
            + (like_count_sq * literal(2))
            + (comment_count_sq * literal(3))
        ).label("relevance_score")

        stmt = (
            select(Post, score_expr)
            .join(User, Post.user_id == User.id)
            .outerjoin(ProjectDetails, ProjectDetails.post_id == Post.id)
            .options(*_post_load_options())
            .where(
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                _accessible_user_clause(viewer_id),
                match_clause,
            )
        )
        if post_type is not None:
            stmt = stmt.where(Post.post_type == post_type)
        if date_from is not None:
            stmt = stmt.where(Post.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(Post.created_at <= date_to)

        if sort == "latest":
            if cursor_created_at is not None and cursor_id is not None:
                stmt = stmt.where(
                    or_(
                        Post.created_at < cursor_created_at,
                        and_(Post.created_at == cursor_created_at, Post.id < cursor_id),
                    )
                )
            stmt = stmt.order_by(Post.created_at.desc(), Post.id.desc()).limit(limit + 1)
        else:
            if (
                cursor_score is not None
                and cursor_created_at is not None
                and cursor_id is not None
            ):
                stmt = stmt.where(
                    or_(
                        score_expr < cursor_score,
                        and_(score_expr == cursor_score, Post.created_at < cursor_created_at),
                        and_(
                            score_expr == cursor_score,
                            Post.created_at == cursor_created_at,
                            Post.id < cursor_id,
                        ),
                    )
                )
            stmt = stmt.order_by(
                score_expr.desc(), Post.created_at.desc(), Post.id.desc()
            ).limit(limit + 1)

        result = await self._session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]

    async def search_projects_cursor(
        self,
        *,
        query: str | None,
        technology: str | None,
        username: str | None,
        date_from: datetime | None,
        date_to: datetime | None,
        viewer_id: uuid.UUID | None,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Post]:
        """Search accessible published PROJECT posts with optional filters."""
        stmt = (
            select(Post)
            .join(User, Post.user_id == User.id)
            .join(ProjectDetails, ProjectDetails.post_id == Post.id)
            .options(*_post_load_options())
            .where(
                Post.post_type == PostType.PROJECT,
                Post.status == PostStatus.PUBLISHED,
                Post.deleted_at.is_(None),
                _accessible_user_clause(viewer_id),
            )
        )

        if query and query.strip():
            q_like = f"%{query.strip().lower()}%"
            has_tech = exists(
                select(ProjectSkill.id)
                .join(Skill, ProjectSkill.skill_id == Skill.id)
                .where(
                    ProjectSkill.project_id == ProjectDetails.id,
                    Skill.normalized_name.ilike(q_like),
                )
            )
            stmt = stmt.where(
                or_(
                    ProjectDetails.title.ilike(q_like),
                    ProjectDetails.description.ilike(q_like),
                    User.username.ilike(q_like),
                    has_tech,
                )
            )

        if technology and technology.strip():
            tech_norm = technology.strip().lower()
            stmt = stmt.where(
                exists(
                    select(ProjectSkill.id)
                    .join(Skill, ProjectSkill.skill_id == Skill.id)
                    .where(
                        ProjectSkill.project_id == ProjectDetails.id,
                        Skill.normalized_name == tech_norm,
                    )
                )
            )

        if username and username.strip():
            stmt = stmt.where(User.username == username.strip().lower())
        if date_from is not None:
            stmt = stmt.where(Post.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(Post.created_at <= date_to)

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

    async def search_technologies_cursor(
        self,
        *,
        query: str,
        limit: int,
        cursor_name: str | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[Skill]:
        """Search normalized Skill records."""
        q_norm = query.strip().lower()
        q_like = f"%{q_norm}%"
        if self._is_postgres:
            match_clause = or_(
                Skill.normalized_name.ilike(q_like),
                func.similarity(Skill.normalized_name, q_norm) >= 0.2,
            )
        else:
            match_clause = Skill.normalized_name.ilike(q_like)

        stmt = select(Skill).where(match_clause)
        if cursor_name is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    Skill.normalized_name > cursor_name,
                    and_(Skill.normalized_name == cursor_name, Skill.id > cursor_id),
                )
            )
        stmt = stmt.order_by(Skill.normalized_name.asc(), Skill.id.asc()).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_technology_counts(
        self,
        skill_ids: list[uuid.UUID],
    ) -> tuple[dict[uuid.UUID, int], dict[uuid.UUID, int]]:
        """Batch-aggregate developer and project counts for a list of Skill IDs."""
        if not skill_ids:
            return {}, {}

        dev_stmt = (
            select(UserSkill.skill_id, func.count(UserSkill.id))
            .where(UserSkill.skill_id.in_(skill_ids))
            .group_by(UserSkill.skill_id)
        )
        proj_stmt = (
            select(ProjectSkill.skill_id, func.count(ProjectSkill.id))
            .where(ProjectSkill.skill_id.in_(skill_ids))
            .group_by(ProjectSkill.skill_id)
        )
        dev_res = await self._session.execute(dev_stmt)
        proj_res = await self._session.execute(proj_stmt)
        return (
            {row[0]: int(row[1]) for row in dev_res.all()},
            {row[0]: int(row[1]) for row in proj_res.all()},
        )


class SearchHistoryRepository:
    """Encapsulates private SearchHistory persistence with bounded retention."""

    MAX_HISTORY_PER_USER = 50

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_entry(
        self,
        *,
        user_id: uuid.UUID,
        query: str,
        search_type: SearchType,
    ) -> SearchHistory:
        """Create a SearchHistory entry and prune entries beyond MAX_HISTORY_PER_USER."""
        entry = SearchHistory(
            user_id=user_id,
            query=query,
            search_type=search_type,
        )
        self._session.add(entry)
        await self._session.flush()

        # Keep only the latest MAX_HISTORY_PER_USER entries per user
        keep_ids_stmt = (
            select(SearchHistory.id)
            .where(SearchHistory.user_id == user_id)
            .order_by(SearchHistory.created_at.desc(), SearchHistory.id.desc())
            .limit(self.MAX_HISTORY_PER_USER)
        )
        await self._session.execute(
            delete(SearchHistory).where(
                SearchHistory.user_id == user_id,
                ~SearchHistory.id.in_(keep_ids_stmt),
            )
        )
        return entry

    async def list_cursor(
        self,
        *,
        user_id: uuid.UUID,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
    ) -> list[SearchHistory]:
        """List authenticated user's search history newest first."""
        stmt = select(SearchHistory).where(SearchHistory.user_id == user_id)
        if cursor_created_at is not None and cursor_id is not None:
            stmt = stmt.where(
                or_(
                    SearchHistory.created_at < cursor_created_at,
                    and_(
                        SearchHistory.created_at == cursor_created_at,
                        SearchHistory.id < cursor_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            SearchHistory.created_at.desc(), SearchHistory.id.desc()
        ).limit(limit + 1)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def clear_for_user(self, user_id: uuid.UUID) -> int:
        """Delete all search history entries for user_id."""
        stmt = delete(SearchHistory).where(SearchHistory.user_id == user_id)
        result = await self._session.execute(stmt)
        return int(result.rowcount or 0)
