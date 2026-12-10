"""TinyDB persistence and service functions for users and profiles."""

from contextlib import contextmanager
from datetime import datetime
from enum import Enum
import os
from pathlib import Path
from typing import Any, Iterator, Mapping
from uuid import UUID

from tinydb import Query, TinyDB
from tinydb.storages import JSONStorage

from user_models import (
    ProfileRecord,
    ProfileUpdate,
    UserRecord,
    UserRole,
    UserUpdate,
    normalize_email,
)


# Separate from data/suppliers.json so auth records never share supplier storage.
DEFAULT_AUTH_DATABASE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "auth.json"
)
AUTH_DATABASE_PATH = Path(
    os.getenv("AUTH_DATABASE_PATH", str(DEFAULT_AUTH_DATABASE_PATH))
)
USERS_TABLE = "users"
PROFILES_TABLE = "profiles"


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, Enum)):
        return value.isoformat() if isinstance(value, datetime) else value.value
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_values(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="python")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return _json_values(value.value)
    if isinstance(value, Mapping):
        return {key: _json_values(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_values(item) for item in value]
    return value


@contextmanager
def _open_auth_database(db_path: str | Path | None = None) -> Iterator[TinyDB]:
    path = Path(db_path) if db_path is not None else AUTH_DATABASE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    database = TinyDB(path, storage=JSONStorage, default=_json_default)
    try:
        yield database
    finally:
        database.close()


def _validated_uuid(value: str | UUID) -> str:
    return str(UUID(str(value)))


def _user_model(document: Mapping[str, Any]) -> UserRecord:
    return UserRecord.model_validate(dict(document))


def _profile_model(document: Mapping[str, Any]) -> ProfileRecord:
    return ProfileRecord.model_validate(dict(document))


def create_user(
    email: str,
    hashed_password: str,
    profile: ProfileRecord | Mapping[str, Any],
    *,
    is_active: bool = True,
    role: str = "user",
    db_path: str | Path | None = None,
) -> UserRecord:
    """Create a user/profile pair. Caller must provide an encoded password hash."""
    user = UserRecord(
        email=email,
        hashed_password=hashed_password,
        is_active=is_active,
        role=role,
    )
    user_data = _json_values(user)
    profile_data = dict(profile) if isinstance(profile, Mapping) else profile.model_dump()
    profile_data["user_id"] = user.id
    profile_data.pop("id", None)
    linked_profile = ProfileRecord.model_validate(profile_data)

    query = Query()
    with _open_auth_database(db_path) as database:
        users = database.table(USERS_TABLE)
        profiles = database.table(PROFILES_TABLE)
        if users.contains(query.email == user.email):
            raise ValueError("A user with this email already exists")
        if profiles.contains(query.user_id == user.id):
            raise ValueError("A profile is already linked to this user")

        user_doc_id = users.insert(user_data)
        try:
            profiles.insert(_json_values(linked_profile))
        except Exception:
            users.remove(doc_ids=[user_doc_id])
            raise
    return user


def get_user_by_id(
    user_id: str | UUID,
    db_path: str | Path | None = None,
) -> UserRecord | None:
    identifier = _validated_uuid(user_id)
    query = Query()
    with _open_auth_database(db_path) as database:
        document = database.table(USERS_TABLE).get(query.id == identifier)
    return _user_model(document) if document is not None else None


def get_user_by_email(
    email: str,
    db_path: str | Path | None = None,
) -> UserRecord | None:
    query = Query()
    with _open_auth_database(db_path) as database:
        document = database.table(USERS_TABLE).get(
            query.email == normalize_email(email)
        )
    return _user_model(document) if document is not None else None


def list_users(db_path: str | Path | None = None) -> list[UserRecord]:
    with _open_auth_database(db_path) as database:
        documents = database.table(USERS_TABLE).all()
    return [_user_model(document) for document in documents]


def update_user(
    user_id: str | UUID,
    fields: UserUpdate | Mapping[str, Any],
    db_path: str | Path | None = None,
) -> UserRecord | None:
    identifier = _validated_uuid(user_id)
    if isinstance(fields, UserUpdate):
        updates = fields.model_dump(exclude_unset=True, exclude_none=True)
    else:
        updates = UserUpdate.model_validate(fields).model_dump(
            exclude_unset=True,
            exclude_none=True,
        )
    updates.pop("id", None)
    updates = _json_values(updates)
    if "email" in updates:
        updates["email"] = normalize_email(updates["email"])
    if "hashed_password" in updates:
        updates["hashed_password"] = UserRecord(
            email="validation@example.com",
            hashed_password=updates["hashed_password"],
        ).hashed_password
    query = Query()
    with _open_auth_database(db_path) as database:
        users = database.table(USERS_TABLE)
        existing = users.get(query.id == identifier)
        if existing is None:
            return None
        if "email" in updates and updates["email"] != existing["email"]:
            if users.contains(query.email == updates["email"]):
                raise ValueError("A user with this email already exists")
        users.update(updates, query.id == identifier)
        updated = users.get(query.id == identifier)
    return _user_model(updated)


def delete_user(user_id: str | UUID, db_path: str | Path | None = None) -> bool:
    identifier = _validated_uuid(user_id)
    query = Query()
    with _open_auth_database(db_path) as database:
        users = database.table(USERS_TABLE)
        existing = users.get(query.id == identifier)
        if existing is None:
            return False
        database.table(PROFILES_TABLE).remove(query.user_id == identifier)
        users.remove(query.id == identifier)
    return True


def get_profile_by_user_id(
    user_id: str | UUID,
    db_path: str | Path | None = None,
) -> ProfileRecord | None:
    identifier = _validated_uuid(user_id)
    query = Query()
    with _open_auth_database(db_path) as database:
        document = database.table(PROFILES_TABLE).get(query.user_id == identifier)
    return _profile_model(document) if document is not None else None


def get_profile_by_id(
    profile_id: str | UUID,
    db_path: str | Path | None = None,
) -> ProfileRecord | None:
    identifier = _validated_uuid(profile_id)
    query = Query()
    with _open_auth_database(db_path) as database:
        document = database.table(PROFILES_TABLE).get(query.id == identifier)
    return _profile_model(document) if document is not None else None


def update_profile(
    user_id: str | UUID,
    fields: ProfileUpdate | Mapping[str, Any],
    db_path: str | Path | None = None,
) -> ProfileRecord | None:
    identifier = _validated_uuid(user_id)
    updates = (
        fields.model_dump(exclude_unset=True, exclude_none=True)
        if isinstance(fields, ProfileUpdate)
        else {key: value for key, value in fields.items() if value is not None}
    )
    updates.pop("id", None)
    updates.pop("user_id", None)
    if updates:
        ProfileUpdate.model_validate(updates)
    query = Query()
    with _open_auth_database(db_path) as database:
        profiles = database.table(PROFILES_TABLE)
        existing = profiles.get(query.user_id == identifier)
        if existing is None:
            return None
        profiles.update(_json_values(updates), query.user_id == identifier)
        updated = profiles.get(query.user_id == identifier)
    return _profile_model(updated)