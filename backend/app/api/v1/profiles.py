"""Developer profile, skills, experience, and education API routes."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.auth import get_current_verified_user
from app.infrastructure.database import get_db_session
from app.models.user import User
from app.repositories.profile_repository import (
    EducationRepository,
    ExperienceRepository,
    ProfileRepository,
    SkillRepository,
)
from app.repositories.user_repository import UserRepository
from app.schemas.auth import MessageResponse
from app.schemas.profile import (
    EducationCreateRequest,
    EducationListResponse,
    EducationResponse,
    EducationUpdateRequest,
    ExperienceCreateRequest,
    ExperienceListResponse,
    ExperienceResponse,
    ExperienceUpdateRequest,
    PrivateProfileResponse,
    ProfileUpdateRequest,
    PublicProfileResponse,
    SkillsListResponse,
    SkillsReplaceRequest,
)
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/profiles", tags=["profiles"])


def get_profile_service(
    db_session: AsyncSession = Depends(get_db_session),
) -> ProfileService:
    """Wire ProfileService with its repositories."""
    return ProfileService(
        db_session=db_session,
        user_repo=UserRepository(db_session),
        profile_repo=ProfileRepository(db_session),
        skill_repo=SkillRepository(db_session),
        experience_repo=ExperienceRepository(db_session),
        education_repo=EducationRepository(db_session),
    )


@router.get("/me", response_model=PrivateProfileResponse)
async def get_my_profile(
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> PrivateProfileResponse:
    """Retrieve the authenticated developer's own profile and completion."""
    return await profile_service.get_my_profile(user=current_user)


@router.put("/me", response_model=PrivateProfileResponse)
async def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> PrivateProfileResponse:
    """Create or update the authenticated developer's profile."""
    return await profile_service.update_my_profile(user=current_user, payload=payload)


@router.get("/me/skills", response_model=SkillsListResponse)
async def get_my_skills(
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> SkillsListResponse:
    """Retrieve the authenticated developer's skills."""
    skills = await profile_service.get_my_skills(user_id=current_user.id)
    return SkillsListResponse(skills=skills)


@router.put("/me/skills", response_model=SkillsListResponse)
async def replace_my_skills(
    payload: SkillsReplaceRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> SkillsListResponse:
    """Atomically replace the authenticated developer's skills collection."""
    skills = await profile_service.replace_my_skills(
        user_id=current_user.id,
        payload=payload,
    )
    return SkillsListResponse(skills=skills)


@router.get("/me/experience", response_model=ExperienceListResponse)
async def list_my_experience(
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> ExperienceListResponse:
    """List the authenticated developer's experience records."""
    items = await profile_service.list_my_experience(user_id=current_user.id)
    return ExperienceListResponse(
        experiences=[ExperienceResponse.model_validate(item) for item in items]
    )


@router.post(
    "/me/experience",
    response_model=ExperienceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_experience(
    payload: ExperienceCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> ExperienceResponse:
    """Create a new experience record for the authenticated developer."""
    exp = await profile_service.create_experience(
        user_id=current_user.id,
        payload=payload,
    )
    return ExperienceResponse.model_validate(exp)


@router.put("/me/experience/{experience_id}", response_model=ExperienceResponse)
async def update_experience(
    experience_id: uuid.UUID,
    payload: ExperienceUpdateRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> ExperienceResponse:
    """Update an experience record owned by the authenticated developer."""
    exp = await profile_service.update_experience(
        user_id=current_user.id,
        experience_id=experience_id,
        payload=payload,
    )
    return ExperienceResponse.model_validate(exp)


@router.delete("/me/experience/{experience_id}", response_model=MessageResponse)
async def delete_experience(
    experience_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> MessageResponse:
    """Delete an experience record owned by the authenticated developer."""
    await profile_service.delete_experience(
        user_id=current_user.id,
        experience_id=experience_id,
    )
    return MessageResponse(message="Experience deleted successfully.")


@router.get("/me/education", response_model=EducationListResponse)
async def list_my_education(
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> EducationListResponse:
    """List the authenticated developer's education records."""
    items = await profile_service.list_my_education(user_id=current_user.id)
    return EducationListResponse(
        educations=[EducationResponse.model_validate(item) for item in items]
    )


@router.post(
    "/me/education",
    response_model=EducationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_education(
    payload: EducationCreateRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> EducationResponse:
    """Create a new education record for the authenticated developer."""
    edu = await profile_service.create_education(
        user_id=current_user.id,
        payload=payload,
    )
    return EducationResponse.model_validate(edu)


@router.put("/me/education/{education_id}", response_model=EducationResponse)
async def update_education(
    education_id: uuid.UUID,
    payload: EducationUpdateRequest,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> EducationResponse:
    """Update an education record owned by the authenticated developer."""
    edu = await profile_service.update_education(
        user_id=current_user.id,
        education_id=education_id,
        payload=payload,
    )
    return EducationResponse.model_validate(edu)


@router.delete("/me/education/{education_id}", response_model=MessageResponse)
async def delete_education(
    education_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    profile_service: ProfileService = Depends(get_profile_service),
) -> MessageResponse:
    """Delete an education record owned by the authenticated developer."""
    await profile_service.delete_education(
        user_id=current_user.id,
        education_id=education_id,
    )
    return MessageResponse(message="Education deleted successfully.")


@router.get("/{username}", response_model=PublicProfileResponse)
async def get_public_profile(
    username: str,
    profile_service: ProfileService = Depends(get_profile_service),
) -> PublicProfileResponse:
    """Retrieve a developer's public profile by username."""
    return await profile_service.get_public_profile(username=username)
