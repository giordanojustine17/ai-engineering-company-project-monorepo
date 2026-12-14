"""Authentication user and profile schemas, separate from supplier models."""

from datetime import datetime, timezone
from enum import Enum
import re
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from password_policy import validate_password


class UserRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    USER = "user"


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently for storage and lookup."""
    return email.strip().casefold()


def _validate_email(email: str) -> str:
    normalized = normalize_email(email)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
        raise ValueError("A valid email address is required")
    return normalized


def _validate_encoded_password_hash(hashed_password: str) -> str:
    """Reject raw password-like strings; accept common encoded hash formats."""
    known_prefixes = (
        "$2a$", "$2b$", "$2y$", "$argon2", "$pbkdf2-", "$scrypt$",
        "$5$", "$6$", "pbkdf2_", "bcrypt$", "argon2$",
    )
    if not any(hashed_password.startswith(prefix) for prefix in known_prefixes):
        raise ValueError("hashed_password must be an encoded password hash")
    return hashed_password


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserBase(BaseModel):
    model_config = ConfigDict(use_enum_values=True, extra="forbid")

    email: str

    @field_validator("email")
    @classmethod
    def email_is_normalized_and_valid(cls, value: str) -> str:
        return _validate_email(value)


class UserCreate(UserBase):
    """Public registration fields; role and active state are server controlled."""

    password: str = Field(min_length=1, exclude=True)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        return validate_password(value)


class UserRegistration(UserBase):
    """Public registration payload with optional linked profile fields."""

    password: str = Field(min_length=1)
    name: str | None = Field(default=None, min_length=1)
    phone: str | None = None
    address: str | None = None

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        return validate_password(value)


class UserUpdateRequest(BaseModel):
    """Public user-update payload; passwords are plaintext only in transit."""

    model_config = ConfigDict(use_enum_values=True, extra="forbid")

    email: str | None = None
    password: str | None = Field(default=None, min_length=1)
    role: UserRole | None = None

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str | None) -> str | None:
        return validate_password(value) if value is not None else value

    @field_validator("email")
    @classmethod
    def email_is_normalized_and_valid(cls, value: str | None) -> str | None:
        return _validate_email(value) if value is not None else value


class UserRecord(UserBase):
    """Internal persisted user shape; never use as a public response."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    hashed_password: str
    is_active: bool = True
    role: UserRole = UserRole.USER
    created_at: datetime = Field(default_factory=_utc_now)

    @field_validator("id")
    @classmethod
    def id_is_uuid(cls, value: str) -> str:
        return str(UUID(value))

    @field_validator("hashed_password")
    @classmethod
    def password_is_hashed(cls, value: str) -> str:
        return _validate_encoded_password_hash(value)

    @field_validator("created_at")
    @classmethod
    def created_at_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class UserResponse(UserBase):
    """Public user response; hashed_password is intentionally absent."""

    id: str
    is_active: bool
    role: UserRole
    created_at: datetime


class UserUpdate(BaseModel):
    """Administrative/internal mutable user fields (not a registration schema)."""

    model_config = ConfigDict(use_enum_values=True, extra="forbid")

    email: str | None = None
    hashed_password: str | None = None
    is_active: bool | None = None
    role: UserRole | None = None

    @field_validator("email")
    @classmethod
    def email_is_normalized_and_valid(cls, value: str | None) -> str | None:
        return _validate_email(value) if value is not None else value

    @field_validator("hashed_password")
    @classmethod
    def password_is_hashed(cls, value: str | None) -> str | None:
        return _validate_encoded_password_hash(value) if value is not None else value


class ProfileFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    phone: str | None = None
    address: str | None = None


class ProfileCreate(ProfileFields):
    """Profile fields provided alongside account creation."""


class ProfileRecord(ProfileFields):
    """Internal persisted profile linked one-to-one to a user."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str

    @field_validator("id", "user_id")
    @classmethod
    def ids_are_uuids(cls, value: str) -> str:
        return str(UUID(value))


class ProfileResponse(ProfileRecord):
    """Public profile response."""


class UserWithProfileResponse(UserResponse):
    """Authenticated user information with its optional linked profile."""

    profile: ProfileResponse | None = None


class ProfileUpdate(BaseModel):
    """Fields that may be changed on an existing profile."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    phone: str | None = None
    address: str | None = None