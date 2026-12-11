"""Business logic service for posts, project showcases, and media lifecycle."""

import base64
from datetime import datetime, timezone
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
)
from app.infrastructure.media_validator import (
    generate_media_storage_key,
    validate_image_upload,
)
from app.infrastructure.storage import StorageProvider
from app.models.post import MediaType, Post, PostStatus, PostType
from app.models.skill import Skill
from app.models.user import User
from app.repositories.post_repository import PostRepository
from app.repositories.profile_repository import SkillRepository
from app.repositories.user_repository import UserRepository
from app.schemas.post import (
    PostAuthorPublic,
    PostCreateRequest,
    PostListResponse,
    PostMediaResponse,
    PostResponse,
    PostUpdateRequest,
    ProjectDetailsInput,
    ProjectDetailsResponse,
    ProjectPostCreateRequest,
    ProjectTechnologyResponse,
)

logger = logging.getLogger(__name__)


def _encode_cursor(created_at: datetime, post_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{post_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, id_str = decoded.split("|", 1)
        return datetime.fromisoformat(ts_str), uuid.UUID(id_str)
    except (ValueError, UnicodeDecodeError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


class PostService:
    """Orchestrates post CRUD, project showcases, and safe media lifecycle."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        post_repo: PostRepository,
        user_repo: UserRepository,
        skill_repo: SkillRepository,
        storage: StorageProvider,
        settings: Settings,
    ) -> None:
        self._db = db_session
        self._posts = post_repo
        self._users = user_repo
        self._skills = skill_repo
        self._storage = storage
        self._settings = settings

    async def _resolve_skills(self, tech_names: list[str]) -> list[Skill]:
        skills: list[Skill] = []
        for name in tech_names:
            skill = await self._skills.get_or_create_skill(
                name=name,
                normalized_name=name.lower(),
            )
            skills.append(skill)
        return skills

    async def _to_post_response(self, post: Post) -> PostResponse:
        profile = post.author.profile
        author = PostAuthorPublic(
            id=post.author.id,
            username=post.author.username,
            full_name=profile.full_name if profile else None,
            avatar_url=profile.avatar_url if profile else None,
        )

        media_responses: list[PostMediaResponse] = []
        for item in sorted(post.media_items, key=lambda m: m.position):
            url = await self._storage.generate_url(key=item.storage_key)
            media_responses.append(
                PostMediaResponse(
                    id=item.id,
                    url=url,
                    media_type=item.media_type,
                    mime_type=item.mime_type,
                    file_size=item.file_size,
                    width=item.width,
                    height=item.height,
                    position=item.position,
                    alt_text=item.alt_text,
                    created_at=item.created_at,
                )
            )

        project_resp: ProjectDetailsResponse | None = None
        if post.project_details is not None:
            pd = post.project_details
            techs = [
                ProjectTechnologyResponse(
                    id=ps.skill.id,
                    name=ps.skill.name,
                    normalized_name=ps.skill.normalized_name,
                )
                for ps in pd.technologies
            ]
            project_resp = ProjectDetailsResponse(
                id=pd.id,
                title=pd.title,
                description=pd.description,
                github_url=pd.github_url,
                live_demo_url=pd.live_demo_url,
                thumbnail_url=pd.thumbnail_url,
                technologies=techs,
            )

        return PostResponse(
            id=post.id,
            post_type=post.post_type,
            content=post.content,
            status=post.status,
            created_at=post.created_at,
            updated_at=post.updated_at,
            author=author,
            media=media_responses,
            project_details=project_resp,
        )

    async def create_post(
        self,
        *,
        user: User,
        payload: PostCreateRequest,
    ) -> PostResponse:
        """Create a TEXT, MEDIA, or PROJECT post transactionally."""
        post = await self._posts.create_post(
            user_id=user.id,
            post_type=payload.post_type,
            content=payload.content,
            status=payload.status,
        )
        if payload.post_type == PostType.PROJECT and payload.project_details is not None:
            await self._attach_project_details(post.id, payload.project_details)

        await self._db.commit()
        loaded = await self._posts.get_by_id(post.id)
        assert loaded is not None
        return await self._to_post_response(loaded)

    async def create_project_post(
        self,
        *,
        user: User,
        payload: ProjectPostCreateRequest,
    ) -> PostResponse:
        """Create a PROJECT showcase post with normalized technology skills."""
        post = await self._posts.create_post(
            user_id=user.id,
            post_type=PostType.PROJECT,
            content=payload.content,
            status=payload.status,
        )
        await self._attach_project_details(post.id, payload.project_details)
        await self._db.commit()

        loaded = await self._posts.get_by_id(post.id)
        assert loaded is not None
        return await self._to_post_response(loaded)

    async def _attach_project_details(
        self,
        post_id: uuid.UUID,
        details: ProjectDetailsInput,
    ) -> None:
        skills = await self._resolve_skills(details.technologies)
        await self._posts.create_project_details(
            post_id=post_id,
            title=details.title,
            description=details.description,
            github_url=details.github_url,
            live_demo_url=details.live_demo_url,
            thumbnail_url=details.thumbnail_url,
            skills=skills,
        )

    async def get_post(
        self,
        *,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None = None,
    ) -> PostResponse:
        """Retrieve a published post (or draft if requested by its owner)."""
        post = await self._posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Post not found.")
        if post.status == PostStatus.DRAFT and post.user_id != viewer_id:
            raise NotFoundError("Post not found.")
        return await self._to_post_response(post)

    async def list_user_posts(
        self,
        *,
        username: str,
        limit: int = 20,
        cursor: str | None = None,
        viewer_id: uuid.UUID | None = None,
    ) -> PostListResponse:
        """List a user's posts using keyset cursor pagination."""
        user = await self._users.get_by_username(username.strip().lower())
        if user is None or not user.is_active:
            raise NotFoundError("User not found.")

        cursor_created_at: datetime | None = None
        cursor_id: uuid.UUID | None = None
        if cursor is not None:
            cursor_created_at, cursor_id = _decode_cursor(cursor)

        include_drafts = viewer_id == user.id
        rows = await self._posts.list_by_user_cursor(
            user.id,
            limit=limit,
            cursor_created_at=cursor_created_at,
            cursor_id=cursor_id,
            include_drafts=include_drafts,
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = (
            _encode_cursor(page_rows[-1].created_at, page_rows[-1].id)
            if has_more and page_rows
            else None
        )
        items = [await self._to_post_response(row) for row in page_rows]
        return PostListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def update_post(
        self,
        *,
        user: User,
        post_id: uuid.UUID,
        payload: PostUpdateRequest,
    ) -> PostResponse:
        """Update mutable fields on a post after verifying ownership."""
        post = await self._posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Post not found.")
        if post.user_id != user.id:
            raise ForbiddenError("You do not have permission to modify this post.")

        fields_set = payload.model_fields_set
        if "content" in fields_set:
            if post.post_type == PostType.TEXT and not payload.content:
                raise BadRequestError("TEXT posts require non-empty content.")
            post.content = payload.content

        if "status" in fields_set and payload.status is not None:
            post.status = payload.status

        if "project_details" in fields_set:
            if post.post_type != PostType.PROJECT:
                raise BadRequestError("project_details can only be updated on PROJECT posts.")
            if payload.project_details is None or post.project_details is None:
                raise BadRequestError("project_details cannot be removed from a PROJECT post.")
            pd = post.project_details
            pd.title = payload.project_details.title
            pd.description = payload.project_details.description
            pd.github_url = payload.project_details.github_url
            pd.live_demo_url = payload.project_details.live_demo_url
            pd.thumbnail_url = payload.project_details.thumbnail_url
            skills = await self._resolve_skills(payload.project_details.technologies)
            await self._posts.replace_project_skills(project_id=pd.id, skills=skills)

        post.updated_at = datetime.now(timezone.utc)
        await self._db.commit()

        loaded = await self._posts.get_by_id(post.id)
        assert loaded is not None
        return await self._to_post_response(loaded)

    async def delete_post(self, *, user: User, post_id: uuid.UUID) -> None:
        """Soft-delete a post in DB first, then best-effort clean up media objects."""
        post = await self._posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Post not found.")
        if post.user_id != user.id:
            raise ForbiddenError("You do not have permission to delete this post.")

        storage_keys = [m.storage_key for m in post.media_items]
        await self._posts.soft_delete_post(post, datetime.now(timezone.utc))
        await self._db.commit()

        # Only delete storage objects after DB transaction commits safely
        for key in storage_keys:
            deleted = await self._storage.delete(key=key)
            if not deleted:
                logger.warning("Orphaned media cleanup missed key=%s", key)

    async def upload_post_media(
        self,
        *,
        user: User,
        post_id: uuid.UUID,
        data: bytes,
        alt_text: str | None = None,
        position: int | None = None,
    ) -> PostMediaResponse:
        """Validate, upload, and associate an image with a post safely."""
        post = await self._posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Post not found.")
        if post.user_id != user.id:
            raise ForbiddenError("You do not have permission to upload media to this post.")
        if post.post_type not in (PostType.MEDIA, PostType.PROJECT):
            raise BadRequestError("Media uploads are only supported on MEDIA and PROJECT posts.")
        if len(post.media_items) >= self._settings.MEDIA_MAX_IMAGES_PER_POST:
            raise BadRequestError("Maximum number of images per post exceeded.")

        validated = validate_image_upload(
            data,
            max_size_bytes=self._settings.MEDIA_MAX_FILE_SIZE_BYTES,
            max_width=self._settings.MEDIA_MAX_IMAGE_WIDTH,
            max_height=self._settings.MEDIA_MAX_IMAGE_HEIGHT,
        )
        storage_key = generate_media_storage_key(
            post_id=post.id,
            extension=validated.extension,
        )
        target_position = position if position is not None else len(post.media_items)

        await self._storage.upload(
            key=storage_key,
            data=validated.data,
            content_type=validated.mime_type,
        )

        try:
            media = await self._posts.add_media(
                post_id=post.id,
                storage_key=storage_key,
                media_type=MediaType.IMAGE,
                mime_type=validated.mime_type,
                file_size=validated.file_size,
                width=validated.width,
                height=validated.height,
                position=target_position,
                alt_text=alt_text.strip() if alt_text else None,
            )
            await self._db.commit()
        except Exception:
            await self._db.rollback()
            # Compensating cleanup so failed DB persistence never leaves orphaned objects
            await self._storage.delete(key=storage_key)
            raise

        url = await self._storage.generate_url(key=media.storage_key)
        return PostMediaResponse(
            id=media.id,
            url=url,
            media_type=media.media_type,
            mime_type=media.mime_type,
            file_size=media.file_size,
            width=media.width,
            height=media.height,
            position=media.position,
            alt_text=media.alt_text,
            created_at=media.created_at,
        )

    async def delete_post_media(
        self,
        *,
        user: User,
        post_id: uuid.UUID,
        media_id: uuid.UUID,
    ) -> None:
        """Delete a media item from DB first, then remove its storage object."""
        post = await self._posts.get_by_id(post_id)
        if post is None:
            raise NotFoundError("Post not found.")
        if post.user_id != user.id:
            raise ForbiddenError("You do not have permission to delete media from this post.")

        media = await self._posts.get_media_by_id(post_id=post.id, media_id=media_id)
        if media is None:
            raise NotFoundError("Media item not found.")

        storage_key = media.storage_key
        await self._posts.delete_media(media)
        await self._db.commit()

        await self._storage.delete(key=storage_key)
