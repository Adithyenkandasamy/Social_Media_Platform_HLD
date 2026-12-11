"""Pydantic v2 schemas for developer profiles, skills, experience, and education."""

from datetime import date, datetime
import uuid

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    field_validator,
    model_validator,
)

from app.models.experience import EmploymentType
from app.models.skill import SkillProficiency

_HTTP_URL_ADAPTER = TypeAdapter(AnyHttpUrl)


def _validate_optional_http_url(value: str | None) -> str | None:
    """Validate optional HTTP/HTTPS URL and enforce max length 500."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 500:
        raise ValueError("URL must be at most 500 characters.")
    parsed = _HTTP_URL_ADAPTER.validate_python(cleaned)
    return str(parsed)


class SkillItemRequest(BaseModel):
    """Single skill item submitted when replacing user skills."""

    name: str = Field(min_length=1, max_length=64)
    proficiency: SkillProficiency

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        """Strip whitespace and ensure skill name is non-empty."""
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Skill name cannot be empty.")
        return cleaned


class SkillsReplaceRequest(BaseModel):
    """Payload to atomically replace the user's complete skills collection."""

    skills: list[SkillItemRequest] = Field(max_length=50)

    @model_validator(mode="after")
    def ensure_no_duplicate_skills(self) -> "SkillsReplaceRequest":
        """Reject duplicate skill names (case-insensitive) in a single request."""
        seen: set[str] = set()
        for item in self.skills:
            norm = item.name.lower()
            if norm in seen:
                raise ValueError(f"Duplicate skill '{item.name}' in submission.")
            seen.add(norm)
        return self


class SkillResponse(BaseModel):
    """Serialized developer skill with proficiency."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    normalized_name: str
    proficiency: SkillProficiency


class SkillsListResponse(BaseModel):
    """List of developer skills."""

    skills: list[SkillResponse]


class ExperienceCreateRequest(BaseModel):
    """Payload to create a developer experience entry."""

    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    employment_type: EmploymentType
    start_date: date
    end_date: date | None = None
    is_current: bool = False

    @field_validator("company", "role")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip whitespace and ensure required text is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates_and_current(self) -> "ExperienceCreateRequest":
        """Enforce valid date range and current-employment state."""
        if self.is_current and self.end_date is not None:
            raise ValueError("end_date must be null when is_current is true.")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class ExperienceUpdateRequest(BaseModel):
    """Payload to update a developer experience entry."""

    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    employment_type: EmploymentType
    start_date: date
    end_date: date | None = None
    is_current: bool = False

    @field_validator("company", "role")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip whitespace and ensure required text is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates_and_current(self) -> "ExperienceUpdateRequest":
        """Enforce valid date range and current-employment state."""
        if self.is_current and self.end_date is not None:
            raise ValueError("end_date must be null when is_current is true.")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class ExperienceResponse(BaseModel):
    """Serialized developer experience record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company: str
    role: str
    description: str | None = None
    employment_type: EmploymentType
    start_date: date
    end_date: date | None = None
    is_current: bool
    created_at: datetime
    updated_at: datetime


class ExperienceListResponse(BaseModel):
    """List of developer experience records."""

    experiences: list[ExperienceResponse]


class EducationCreateRequest(BaseModel):
    """Payload to create a developer education entry."""

    institution: str = Field(min_length=1, max_length=160)
    degree: str = Field(min_length=1, max_length=120)
    field_of_study: str | None = Field(default=None, max_length=120)
    start_date: date
    end_date: date | None = None

    @field_validator("institution", "degree")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip whitespace and ensure required text is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates(self) -> "EducationCreateRequest":
        """Enforce valid education date range."""
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class EducationUpdateRequest(BaseModel):
    """Payload to update a developer education entry."""

    institution: str = Field(min_length=1, max_length=160)
    degree: str = Field(min_length=1, max_length=120)
    field_of_study: str | None = Field(default=None, max_length=120)
    start_date: date
    end_date: date | None = None

    @field_validator("institution", "degree")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Strip whitespace and ensure required text is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates(self) -> "EducationUpdateRequest":
        """Enforce valid education date range."""
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        return self


class EducationResponse(BaseModel):
    """Serialized developer education record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution: str
    degree: str
    field_of_study: str | None = None
    start_date: date
    end_date: date | None = None
    created_at: datetime
    updated_at: datetime


class EducationListResponse(BaseModel):
    """List of developer education records."""

    educations: list[EducationResponse]


class ProfileUpdateRequest(BaseModel):
    """Payload to update the authenticated developer's profile."""

    full_name: str | None = Field(default=None, max_length=120)
    headline: str | None = Field(default=None, max_length=160)
    bio: str | None = Field(default=None, max_length=2000)
    avatar_url: str | None = Field(default=None, max_length=500)
    location: str | None = Field(default=None, max_length=120)
    github_url: str | None = Field(default=None, max_length=500)
    linkedin_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    website_url: str | None = Field(default=None, max_length=500)

    @field_validator("avatar_url", "github_url", "linkedin_url", "portfolio_url", "website_url")
    @classmethod
    def check_urls(cls, value: str | None) -> str | None:
        """Validate HTTP/HTTPS URLs."""
        return _validate_optional_http_url(value)

    @field_validator("full_name", "headline", "bio", "location")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Trim whitespace and convert empty strings to None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProfileCompletionResponse(BaseModel):
    """Computed profile completion breakdown."""

    percentage: int = Field(ge=0, le=100)
    completed_fields: list[str]
    missing_fields: list[str]


class PublicProfileResponse(BaseModel):
    """Publicly visible developer profile (no private auth or email fields)."""

    username: str
    full_name: str | None = None
    headline: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    location: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    website_url: str | None = None
    skills: list[SkillResponse]
    experiences: list[ExperienceResponse]
    educations: list[EducationResponse]


class PrivateProfileResponse(PublicProfileResponse):
    """Authenticated user's own profile including completion breakdown."""

    user_id: uuid.UUID
    completion: ProfileCompletionResponse
