"""Repositories for developer profiles, skills, experiences, and education."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.exceptions import ConflictError
from app.models.education import DeveloperEducation
from app.models.experience import DeveloperExperience, EmploymentType
from app.models.profile import DeveloperProfile
from app.models.skill import Skill, SkillProficiency, UserSkill


class ProfileRepository:
    """Encapsulates persistence for DeveloperProfile entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_id(self, user_id: uuid.UUID) -> DeveloperProfile | None:
        """Fetch a DeveloperProfile by owning user ID."""
        stmt = select(DeveloperProfile).where(DeveloperProfile.user_id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_for_user(
        self,
        user_id: uuid.UUID,
        *,
        data: dict[str, str | None],
    ) -> DeveloperProfile:
        """Create or update the user's DeveloperProfile."""
        profile = await self.get_by_user_id(user_id)
        if profile is None:
            profile = DeveloperProfile(user_id=user_id, **data)
            self._session.add(profile)
        else:
            for field, value in data.items():
                setattr(profile, field, value)
        await self._session.flush()
        return profile


class SkillRepository:
    """Encapsulates persistence for canonical Skills and UserSkill associations."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_user(self, user_id: uuid.UUID) -> list[UserSkill]:
        """List all skills for a user ordered by skill name."""
        stmt = (
            select(UserSkill)
            .options(joinedload(UserSkill.skill))
            .join(Skill, UserSkill.skill_id == Skill.id)
            .where(UserSkill.user_id == user_id)
            .order_by(Skill.normalized_name.asc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_or_create_skill(self, *, name: str, normalized_name: str) -> Skill:
        """Fetch an existing canonical Skill by normalized_name or create it."""
        stmt = select(Skill).where(Skill.normalized_name == normalized_name)
        result = await self._session.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing is not None:
            return existing

        skill = Skill(name=name, normalized_name=normalized_name)
        self._session.add(skill)
        try:
            await self._session.flush()
            return skill
        except IntegrityError:
            # Handle concurrent creation of the same normalized skill cleanly
            await self._session.rollback()
            retry = await self._session.execute(stmt)
            found = retry.scalar_one_or_none()
            if found is not None:
                return found
            raise

    async def replace_for_user(
        self,
        user_id: uuid.UUID,
        items: list[tuple[str, str, SkillProficiency]],
    ) -> list[UserSkill]:
        """Atomically replace a user's complete skills collection."""
        await self._session.execute(
            delete(UserSkill).where(UserSkill.user_id == user_id)
        )
        await self._session.flush()

        for display_name, normalized_name, proficiency in items:
            skill = await self.get_or_create_skill(
                name=display_name,
                normalized_name=normalized_name,
            )
            assoc = UserSkill(
                user_id=user_id,
                skill_id=skill.id,
                proficiency=proficiency,
            )
            self._session.add(assoc)

        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("Duplicate skill association detected.") from exc

        return await self.list_for_user(user_id)


class ExperienceRepository:
    """Encapsulates persistence for DeveloperExperience records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_user(self, user_id: uuid.UUID) -> list[DeveloperExperience]:
        """List experiences ordered with current roles first, then most recent start_date."""
        stmt = (
            select(DeveloperExperience)
            .where(DeveloperExperience.user_id == user_id)
            .order_by(
                DeveloperExperience.is_current.desc(),
                DeveloperExperience.start_date.desc(),
                DeveloperExperience.created_at.desc(),
            )
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, experience_id: uuid.UUID) -> DeveloperExperience | None:
        """Fetch an experience record by ID."""
        stmt = select(DeveloperExperience).where(DeveloperExperience.id == experience_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        company: str,
        role: str,
        description: str | None,
        employment_type: EmploymentType,
        start_date: object,
        end_date: object,
        is_current: bool,
    ) -> DeveloperExperience:
        """Create and flush a DeveloperExperience record."""
        exp = DeveloperExperience(
            user_id=user_id,
            company=company,
            role=role,
            description=description,
            employment_type=employment_type,
            start_date=start_date,
            end_date=end_date,
            is_current=is_current,
        )
        self._session.add(exp)
        await self._session.flush()
        return exp

    async def update(
        self,
        exp: DeveloperExperience,
        *,
        data: dict[str, object],
    ) -> DeveloperExperience:
        """Update fields on an existing DeveloperExperience record."""
        for field, value in data.items():
            setattr(exp, field, value)
        await self._session.flush()
        return exp

    async def delete(self, exp: DeveloperExperience) -> None:
        """Delete a DeveloperExperience record."""
        await self._session.delete(exp)
        await self._session.flush()


class EducationRepository:
    """Encapsulates persistence for DeveloperEducation records."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_user(self, user_id: uuid.UUID) -> list[DeveloperEducation]:
        """List education entries ordered by most recent start_date."""
        stmt = (
            select(DeveloperEducation)
            .where(DeveloperEducation.user_id == user_id)
            .order_by(
                DeveloperEducation.start_date.desc(),
                DeveloperEducation.created_at.desc(),
            )
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, education_id: uuid.UUID) -> DeveloperEducation | None:
        """Fetch an education record by ID."""
        stmt = select(DeveloperEducation).where(DeveloperEducation.id == education_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        institution: str,
        degree: str,
        field_of_study: str | None,
        start_date: object,
        end_date: object,
    ) -> DeveloperEducation:
        """Create and flush a DeveloperEducation record."""
        edu = DeveloperEducation(
            user_id=user_id,
            institution=institution,
            degree=degree,
            field_of_study=field_of_study,
            start_date=start_date,
            end_date=end_date,
        )
        self._session.add(edu)
        await self._session.flush()
        return edu

    async def update(
        self,
        edu: DeveloperEducation,
        *,
        data: dict[str, object],
    ) -> DeveloperEducation:
        """Update fields on an existing DeveloperEducation record."""
        for field, value in data.items():
            setattr(edu, field, value)
        await self._session.flush()
        return edu

    async def delete(self, edu: DeveloperEducation) -> None:
        """Delete a DeveloperEducation record."""
        await self._session.delete(edu)
        await self._session.flush()
