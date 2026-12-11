"""Business logic service for developer profiles, skills, experience, and education."""

import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.models.education import DeveloperEducation
from app.models.experience import DeveloperExperience
from app.models.profile import DeveloperProfile
from app.models.skill import UserSkill
from app.models.user import User
from app.repositories.profile_repository import (
    EducationRepository,
    ExperienceRepository,
    ProfileRepository,
    SkillRepository,
)
from app.repositories.user_repository import UserRepository
from app.schemas.profile import (
    EducationCreateRequest,
    EducationResponse,
    EducationUpdateRequest,
    ExperienceCreateRequest,
    ExperienceResponse,
    ExperienceUpdateRequest,
    PrivateProfileResponse,
    ProfileCompletionResponse,
    ProfileUpdateRequest,
    PublicProfileResponse,
    SkillResponse,
    SkillsReplaceRequest,
)

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,32}$")


class ProfileService:
    """Orchestrates developer profile, skills, experience, and education operations."""

    def __init__(
        self,
        *,
        db_session: AsyncSession,
        user_repo: UserRepository,
        profile_repo: ProfileRepository,
        skill_repo: SkillRepository,
        experience_repo: ExperienceRepository,
        education_repo: EducationRepository,
    ) -> None:
        self._db = db_session
        self._users = user_repo
        self._profiles = profile_repo
        self._skills = skill_repo
        self._experiences = experience_repo
        self._educations = education_repo

    @staticmethod
    def _to_skill_responses(user_skills: list[UserSkill]) -> list[SkillResponse]:
        return [
            SkillResponse(
                id=us.skill.id,
                name=us.skill.name,
                normalized_name=us.skill.normalized_name,
                proficiency=us.proficiency,
            )
            for us in user_skills
        ]

    @staticmethod
    def calculate_completion(
        *,
        profile: DeveloperProfile | None,
        skills: list[UserSkill],
        experiences: list[DeveloperExperience],
        educations: list[DeveloperEducation],
    ) -> ProfileCompletionResponse:
        """Compute profile completion percentage and field breakdown dynamically."""
        checks: list[tuple[str, bool]] = [
            ("full_name", bool(profile and profile.full_name)),
            ("headline", bool(profile and profile.headline)),
            ("bio", bool(profile and profile.bio)),
            ("avatar_url", bool(profile and profile.avatar_url)),
            ("skills", len(skills) > 0),
            (
                "github_or_portfolio_url",
                bool(profile and (profile.github_url or profile.portfolio_url)),
            ),
            ("experience", len(experiences) > 0),
            ("education", len(educations) > 0),
        ]
        completed = [name for name, ok in checks if ok]
        missing = [name for name, ok in checks if not ok]
        percentage = round((len(completed) / len(checks)) * 100)
        return ProfileCompletionResponse(
            percentage=percentage,
            completed_fields=completed,
            missing_fields=missing,
        )

    async def _assemble_private_profile(self, user: User) -> PrivateProfileResponse:
        profile = await self._profiles.get_by_user_id(user.id)
        skills = await self._skills.list_for_user(user.id)
        experiences = await self._experiences.list_for_user(user.id)
        educations = await self._educations.list_for_user(user.id)
        completion = self.calculate_completion(
            profile=profile,
            skills=skills,
            experiences=experiences,
            educations=educations,
        )
        return PrivateProfileResponse(
            user_id=user.id,
            username=user.username,
            full_name=profile.full_name if profile else None,
            headline=profile.headline if profile else None,
            bio=profile.bio if profile else None,
            avatar_url=profile.avatar_url if profile else None,
            location=profile.location if profile else None,
            github_url=profile.github_url if profile else None,
            linkedin_url=profile.linkedin_url if profile else None,
            portfolio_url=profile.portfolio_url if profile else None,
            website_url=profile.website_url if profile else None,
            skills=self._to_skill_responses(skills),
            experiences=[ExperienceResponse.model_validate(e) for e in experiences],
            educations=[EducationResponse.model_validate(e) for e in educations],
            completion=completion,
        )

    async def get_my_profile(self, *, user: User) -> PrivateProfileResponse:
        """Retrieve the authenticated developer's own profile and completion."""
        return await self._assemble_private_profile(user)

    async def update_my_profile(
        self,
        *,
        user: User,
        payload: ProfileUpdateRequest,
    ) -> PrivateProfileResponse:
        """Create or update the authenticated developer's profile."""
        await self._profiles.upsert_for_user(
            user.id,
            data=payload.model_dump(),
        )
        await self._db.commit()
        return await self._assemble_private_profile(user)

    async def get_public_profile(self, *, username: str) -> PublicProfileResponse:
        """Retrieve a public developer profile by username."""
        cleaned = username.strip().lower()
        if not _USERNAME_RE.match(cleaned):
            raise BadRequestError("Invalid username format.")

        user = await self._users.get_by_username(cleaned)
        if user is None or not user.is_active:
            raise NotFoundError("Developer profile not found.")

        profile = await self._profiles.get_by_user_id(user.id)
        skills = await self._skills.list_for_user(user.id)
        experiences = await self._experiences.list_for_user(user.id)
        educations = await self._educations.list_for_user(user.id)

        return PublicProfileResponse(
            username=user.username,
            full_name=profile.full_name if profile else None,
            headline=profile.headline if profile else None,
            bio=profile.bio if profile else None,
            avatar_url=profile.avatar_url if profile else None,
            location=profile.location if profile else None,
            github_url=profile.github_url if profile else None,
            linkedin_url=profile.linkedin_url if profile else None,
            portfolio_url=profile.portfolio_url if profile else None,
            website_url=profile.website_url if profile else None,
            skills=self._to_skill_responses(skills),
            experiences=[ExperienceResponse.model_validate(e) for e in experiences],
            educations=[EducationResponse.model_validate(e) for e in educations],
        )

    async def get_my_skills(self, *, user_id: uuid.UUID) -> list[SkillResponse]:
        """Retrieve the authenticated developer's skills."""
        skills = await self._skills.list_for_user(user_id)
        return self._to_skill_responses(skills)

    async def replace_my_skills(
        self,
        *,
        user_id: uuid.UUID,
        payload: SkillsReplaceRequest,
    ) -> list[SkillResponse]:
        """Atomically replace the authenticated developer's skills collection."""
        normalized_items = [
            (item.name, item.name.lower(), item.proficiency)
            for item in payload.skills
        ]
        updated = await self._skills.replace_for_user(user_id, normalized_items)
        await self._db.commit()
        return self._to_skill_responses(updated)

    async def list_my_experience(self, *, user_id: uuid.UUID) -> list[DeveloperExperience]:
        """List all experience entries for the authenticated user."""
        return await self._experiences.list_for_user(user_id)

    async def create_experience(
        self,
        *,
        user_id: uuid.UUID,
        payload: ExperienceCreateRequest,
    ) -> DeveloperExperience:
        """Create a new experience entry for the authenticated user."""
        exp = await self._experiences.create(
            user_id=user_id,
            company=payload.company,
            role=payload.role,
            description=payload.description,
            employment_type=payload.employment_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
            is_current=payload.is_current,
        )
        await self._db.commit()
        await self._db.refresh(exp)
        return exp

    async def update_experience(
        self,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
        payload: ExperienceUpdateRequest,
    ) -> DeveloperExperience:
        """Update an experience entry after verifying ownership."""
        exp = await self._experiences.get_by_id(experience_id)
        if exp is None:
            raise NotFoundError("Experience record not found.")
        if exp.user_id != user_id:
            raise ForbiddenError("You do not have permission to modify this experience.")

        updated = await self._experiences.update(exp, data=payload.model_dump())
        await self._db.commit()
        await self._db.refresh(updated)
        return updated

    async def delete_experience(
        self,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
    ) -> None:
        """Delete an experience entry after verifying ownership."""
        exp = await self._experiences.get_by_id(experience_id)
        if exp is None:
            raise NotFoundError("Experience record not found.")
        if exp.user_id != user_id:
            raise ForbiddenError("You do not have permission to delete this experience.")

        await self._experiences.delete(exp)
        await self._db.commit()

    async def list_my_education(self, *, user_id: uuid.UUID) -> list[DeveloperEducation]:
        """List all education entries for the authenticated user."""
        return await self._educations.list_for_user(user_id)

    async def create_education(
        self,
        *,
        user_id: uuid.UUID,
        payload: EducationCreateRequest,
    ) -> DeveloperEducation:
        """Create a new education entry for the authenticated user."""
        edu = await self._educations.create(
            user_id=user_id,
            institution=payload.institution,
            degree=payload.degree,
            field_of_study=payload.field_of_study,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        await self._db.commit()
        await self._db.refresh(edu)
        return edu

    async def update_education(
        self,
        *,
        user_id: uuid.UUID,
        education_id: uuid.UUID,
        payload: EducationUpdateRequest,
    ) -> DeveloperEducation:
        """Update an education entry after verifying ownership."""
        edu = await self._educations.get_by_id(education_id)
        if edu is None:
            raise NotFoundError("Education record not found.")
        if edu.user_id != user_id:
            raise ForbiddenError("You do not have permission to modify this education.")

        updated = await self._educations.update(edu, data=payload.model_dump())
        await self._db.commit()
        await self._db.refresh(updated)
        return updated

    async def delete_education(
        self,
        *,
        user_id: uuid.UUID,
        education_id: uuid.UUID,
    ) -> None:
        """Delete an education entry after verifying ownership."""
        edu = await self._educations.get_by_id(education_id)
        if edu is None:
            raise NotFoundError("Education record not found.")
        if edu.user_id != user_id:
            raise ForbiddenError("You do not have permission to delete this education.")

        await self._educations.delete(edu)
        await self._db.commit()
