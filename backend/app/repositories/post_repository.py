"""Repository for posts, post media, and project showcase details."""

from datetime import datetime
import uuid

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.exceptions import ConflictError
from app.models.post import (
    MediaType,
    Post,
    PostMedia,
    PostStatus,
    PostType,
    ProjectDetails,
    ProjectSkill,
)
from app.models.skill import Skill
from app.models.user import User


def _post_load_options() -> tuple[object, ...]:
    """Eager-load relationships needed for PostResponse without N+1 queries."""
    return (
        selectinload(Post.author).joinedload(User.profile),
        selectinload(Post.media_items),
        selectinload(Post.project_details)
        .selectinload(ProjectDetails.technologies)
        .joinedload(ProjectSkill.skill),
    )


class PostRepository:
    """Encapsulates persistence for Post, PostMedia, and ProjectDetails."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(
        self,
        post_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Post | None:
        """Fetch a post by ID with eager-loaded author, media, and project details."""
        stmt = select(Post).options(*_post_load_options()).where(Post.id == post_id)
        if not include_deleted:
            stmt = stmt.where(Post.deleted_at.is_(None))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user_cursor(
        self,
        user_id: uuid.UUID,
        *,
        limit: int,
        cursor_created_at: datetime | None = None,
        cursor_id: uuid.UUID | None = None,
        include_drafts: bool = False,
    ) -> list[Post]:
        """List non-deleted posts for a user using keyset cursor pagination."""
        stmt = (
            select(Post)
            .options(*_post_load_options())
            .where(
                Post.user_id == user_id,
                Post.deleted_at.is_(None),
            )
        )
        if not include_drafts:
            stmt = stmt.where(Post.status == PostStatus.PUBLISHED)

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

    async def create_post(
        self,
        *,
        user_id: uuid.UUID,
        post_type: PostType,
        content: str | None,
        status: PostStatus,
    ) -> Post:
        """Create and flush a new Post."""
        post = Post(
            user_id=user_id,
            post_type=post_type,
            content=content,
            status=status,
        )
        self._session.add(post)
        await self._session.flush()
        return post

    async def create_project_details(
        self,
        *,
        post_id: uuid.UUID,
        title: str,
        description: str,
        github_url: str | None,
        live_demo_url: str | None,
        thumbnail_url: str | None,
        skills: list[Skill],
    ) -> ProjectDetails:
        """Create ProjectDetails and normalized ProjectSkill associations."""
        project = ProjectDetails(
            post_id=post_id,
            title=title,
            description=description,
            github_url=github_url,
            live_demo_url=live_demo_url,
            thumbnail_url=thumbnail_url,
        )
        self._session.add(project)
        await self._session.flush()

        for skill in skills:
            self._session.add(ProjectSkill(project_id=project.id, skill_id=skill.id))
        await self._session.flush()
        return project

    async def replace_project_skills(
        self,
        *,
        project_id: uuid.UUID,
        skills: list[Skill],
    ) -> None:
        """Replace normalized technology skills on an existing ProjectDetails."""
        await self._session.execute(
            delete(ProjectSkill).where(ProjectSkill.project_id == project_id)
        )
        for skill in skills:
            self._session.add(ProjectSkill(project_id=project_id, skill_id=skill.id))
        await self._session.flush()

    async def add_media(
        self,
        *,
        post_id: uuid.UUID,
        storage_key: str,
        media_type: MediaType,
        mime_type: str,
        file_size: int,
        width: int,
        height: int,
        position: int,
        alt_text: str | None,
    ) -> PostMedia:
        """Attach a PostMedia record, translating duplicate key violations to ConflictError."""
        media = PostMedia(
            post_id=post_id,
            storage_key=storage_key,
            media_type=media_type,
            mime_type=mime_type,
            file_size=file_size,
            width=width,
            height=height,
            position=position,
            alt_text=alt_text,
        )
        self._session.add(media)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("Duplicate media association.") from exc
        return media

    async def get_media_by_id(
        self,
        *,
        post_id: uuid.UUID,
        media_id: uuid.UUID,
    ) -> PostMedia | None:
        """Fetch a PostMedia item scoped to a specific post."""
        stmt = select(PostMedia).where(
            PostMedia.id == media_id,
            PostMedia.post_id == post_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def delete_media(self, media: PostMedia) -> None:
        """Delete a PostMedia record."""
        await self._session.delete(media)
        await self._session.flush()

    async def soft_delete_post(self, post: Post, deleted_at: datetime) -> None:
        """Mark a post as soft-deleted."""
        post.deleted_at = deleted_at
        await self._session.flush()
