from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from user_models import (
    ProfileCreate,
    ProfileRecord,
    ProfileResponse,
    ProfileUpdate,
    UserCreate,
    UserRegistration,
    UserRecord,
    UserResponse,
    UserRole,
    UserUpdateRequest,
    UserUpdate,
)


BCRYPT_HASH = "$2b$12$abcdefghijklmnopqrstuuabcdefghijklmnopqrstuu1234567890123"


def test_user_record_defaults_uuid_active_user_role_and_utc_timestamp():
    user = UserRecord(email=" Person@Example.com ", hashed_password=BCRYPT_HASH)

    assert UUID(user.id)
    assert user.email == "person@example.com"
    assert user.is_active is True
    assert user.role == UserRole.USER.value
    assert user.created_at.tzinfo == timezone.utc


def test_user_record_accepts_only_supported_roles():
    for role in ("admin", "manager", "user"):
        assert UserRecord(email="a@example.com", hashed_password=BCRYPT_HASH, role=role)
    with pytest.raises(ValidationError):
        UserRecord(email="a@example.com", hashed_password=BCRYPT_HASH, role="owner")


def test_public_registration_cannot_assign_role_or_active_flag():
    with pytest.raises(ValidationError):
        UserCreate.model_validate(
            {"email": "person@example.com", "password": "secret", "role": "admin"}
        )
    with pytest.raises(ValidationError):
        UserCreate.model_validate(
            {"email": "person@example.com", "password": "secret", "is_active": False}
        )


@pytest.mark.parametrize("schema", [UserCreate, UserRegistration])
def test_registration_schemas_validate_password_utf8_byte_boundary(schema):
    assert schema.model_validate({"email": "person@example.com", "password": "a" * 72})
    with pytest.raises(ValidationError):
        schema.model_validate({"email": "person@example.com", "password": "a" * 73})


def test_user_update_schema_validates_password_utf8_byte_boundary():
    assert UserUpdateRequest.model_validate({"password": "é" * 36}).password == "é" * 36
    with pytest.raises(ValidationError):
        UserUpdateRequest.model_validate({"password": "é" * 37})


def test_user_responses_never_expose_password_hash():
    user = UserRecord(email="person@example.com", hashed_password=BCRYPT_HASH)
    response = UserResponse.model_validate(
        user.model_dump(include={"email", "id", "is_active", "role", "created_at"})
    )

    assert "hashed_password" not in response.model_dump()
    assert "password" not in response.model_dump()
    with pytest.raises(ValidationError):
        UserResponse.model_validate(user.model_dump())


def test_internal_user_record_rejects_plaintext_password():
    with pytest.raises(ValidationError, match="encoded password hash"):
        UserRecord(email="person@example.com", hashed_password="plain-text-secret")


def test_user_update_hash_is_validated_and_extra_fields_rejected():
    with pytest.raises(ValidationError):
        UserUpdate.model_validate({"hashed_password": "plaintext"})
    with pytest.raises(ValidationError):
        UserUpdate.model_validate({"password": "plaintext"})


def test_invalid_email_is_rejected_and_case_and_whitespace_normalized():
    assert UserRecord(email=" Person@Example.COM ", hashed_password=BCRYPT_HASH).email == "person@example.com"
    with pytest.raises(ValidationError):
        UserRecord(email="not-an-email", hashed_password=BCRYPT_HASH)


def test_profile_schemas_validate_uuid_references_and_separate_responses():
    user_id = "e1a5cf29-27b4-4b8d-90e7-4e0cb706e0e6"
    profile = ProfileRecord(user_id=user_id, name="Pat Example", phone="555-0100", address="Medellín")

    assert UUID(profile.id)
    assert profile.user_id == user_id
    assert ProfileResponse.model_validate(profile.model_dump()).name == "Pat Example"
    assert ProfileCreate(name="Pat Example", phone="555-0100", address="Medellín")
    assert ProfileUpdate(phone="555-0101").phone == "555-0101"
    with pytest.raises(ValidationError):
        ProfileRecord(user_id="not-a-uuid", name="Pat", phone="555", address="Somewhere")


def test_naive_created_at_is_interpreted_as_utc():
    user = UserRecord(
        email="person@example.com",
        hashed_password=BCRYPT_HASH,
        created_at=datetime(2026, 12, 10, 12),
    )
    assert user.created_at.utcoffset().total_seconds() == 0
