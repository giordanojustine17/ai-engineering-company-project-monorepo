"""TinyDB persistence and service functions for users and profiles."""

from contextlib import contextmanager
from datetime import datetime, timezone
from enum import Enum
import fcntl
import hmac
import os
from pathlib import Path
import threading
from typing import Any, Callable, Iterator, Mapping
from uuid import UUID

from config import load_service_environment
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
load_service_environment()
DEFAULT_AUTH_DATABASE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "auth.json"
)
AUTH_DATABASE_PATH = Path(
    os.getenv("AUTH_DATABASE_PATH", str(DEFAULT_AUTH_DATABASE_PATH))
)
USERS_TABLE = "users"
PROFILES_TABLE = "profiles"
PASSWORD_RESET_TOKENS_TABLE = "password_reset_tokens"
_PASSWORD_RESET_LOCK = threading.RLock()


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


@contextmanager
def _password_reset_database_lock(
    db_path: str | Path | None = None,
) -> Iterator[None]:
    """Serialize reset-token operations across threads and worker processes."""
    path = Path(db_path) if db_path is not None else AUTH_DATABASE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f"{path.name}.lock")
    with _PASSWORD_RESET_LOCK, lock_path.open("a+b") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _utc_datetime(value: datetime | str) -> datetime:
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def store_password_reset_token(
    token_id: str,
    token_hash: str,
    user_id: str | UUID,
    expires_at: datetime,
    db_path: str | Path | None = None,
) -> None:
    """Persist only a token digest and its lifecycle metadata."""
    identifier = _validated_uuid(user_id)
    record = {
        "jti": _validated_uuid(token_id),
        "token_hash": token_hash,
        "user_id": identifier,
        "expires_at": _utc_datetime(expires_at).isoformat(),
        "used_at": None,
    }
    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            database.table(PASSWORD_RESET_TOKENS_TABLE).insert(record)


def get_password_reset_token(
    token_id: str,
    token_hash: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return a matching reset-token record without exposing the raw token."""
    identifier = _validated_uuid(token_id)
    query = Query()
    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            record = database.table(PASSWORD_RESET_TOKENS_TABLE).get(
                query.jti == identifier
            )
    if record is None or not hmac.compare_digest(record["token_hash"], token_hash):
        return None
    return dict(record)


def consume_password_reset_token(
    token_id: str,
    token_hash: str,
    *,
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> str | None:
    """Atomically mark a valid, unused reset token as used and return its user."""
    identifier = _validated_uuid(token_id)
    current_time = _utc_datetime(now or datetime.now(timezone.utc))
    query = Query()
    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            table = database.table(PASSWORD_RESET_TOKENS_TABLE)
            record = table.get(query.jti == identifier)
            if record is None or not hmac.compare_digest(
                record["token_hash"], token_hash
            ):
                return None
            if record["used_at"] is not None:
                return None
            if _utc_datetime(record["expires_at"]) <= current_time:
                return None
            table.update({"used_at": current_time.isoformat()}, query.jti == identifier)
            return str(record["user_id"])


def invalidate_password_reset_tokens(
    user_id: str | UUID,
    *,
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Mark every unused reset token for a user as used; return count invalidated."""
    identifier = _validated_uuid(user_id)
    current_time = _utc_datetime(now or datetime.now(timezone.utc)).isoformat()
    query = Query()
    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            return _invalidate_unused_password_reset_tokens(
                database.table(PASSWORD_RESET_TOKENS_TABLE),
                identifier,
                current_time,
            )


def _invalidate_unused_password_reset_tokens(
    tokens: Any,
    user_id: str,
    current_time: str,
) -> int:
    """Invalidate reset tokens using a caller-held reset-database lock."""
    query = Query()
    condition = (query.user_id == user_id) & (query.used_at == None)  # noqa: E711
    records = tokens.search(condition)
    tokens.update({"used_at": current_time}, condition)
    return len(records)


def complete_password_reset(
    token_id: str,
    token_hash: str,
    user_id: str | UUID,
    new_hashed_password: str,
    *,
    now: datetime | None = None,
    db_path: str | Path | None = None,
) -> bool:
    """Update a user's password and invalidate reset tokens under one lock.

    The reset token is rechecked while holding the lock, so concurrent callers
    cannot both complete the same reset. If the user update reports no change,
    no token is consumed.
    """
    token_identifier = _validated_uuid(token_id)
    user_identifier = _validated_uuid(user_id)
    current_time = _utc_datetime(now or datetime.now(timezone.utc)).isoformat()
    query = Query()

    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            users = database.table(USERS_TABLE)
            tokens = database.table(PASSWORD_RESET_TOKENS_TABLE)
            token_record = tokens.get(query.jti == token_identifier)
            if (
                token_record is None
                or token_record["user_id"] != user_identifier
                or token_record["used_at"] is not None
                or not hmac.compare_digest(token_record["token_hash"], token_hash)
                or _utc_datetime(token_record["expires_at"])
                <= _utc_datetime(now or datetime.now(timezone.utc))
            ):
                return False

            user_record = users.get(query.id == user_identifier)
            if user_record is None or not user_record["is_active"]:
                return False

            updated_user_ids = users.update(
                {"hashed_password": new_hashed_password},
                query.id == user_identifier,
            )
            if not updated_user_ids:
                raise RuntimeError("Password update did not affect a user record")

            try:
                invalidated_ids = tokens.update(
                    {"used_at": current_time},
                    (query.user_id == user_identifier) & (query.used_at == None),  # noqa: E711
                )
                if not invalidated_ids or token_record.doc_id not in invalidated_ids:
                    # Do not report success if the one-time token could not be
                    # marked used. Restore the previous hash before returning.
                    users.update(
                        {"hashed_password": user_record["hashed_password"]},
                        query.id == user_identifier,
                    )
                    raise RuntimeError("Reset token could not be invalidated")
            except Exception:
                # Best-effort rollback for ordinary storage errors. TinyDB is
                # not transactional; see the API documentation/limitations.
                users.update(
                    {"hashed_password": user_record["hashed_password"]},
                    query.id == user_identifier,
                )
                raise

    return True


def change_user_password(
    user_id: str | UUID,
    new_hashed_password: str,
    verify_current_password: Callable[[str], bool],
    *,
    db_path: str | Path | None = None,
) -> bool:
    """Verify and change a user's password while holding the reset DB lock.

    Password verification runs against the latest stored hash inside the same
    lock as the update and reset-token invalidation. Returns False when the
    user is missing/inactive or the current password is incorrect.
    """
    identifier = _validated_uuid(user_id)
    query = Query()

    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            users = database.table(USERS_TABLE)
            tokens = database.table(PASSWORD_RESET_TOKENS_TABLE)
            user_record = users.get(query.id == identifier)
            if user_record is None or not user_record["is_active"]:
                return False
            if not verify_current_password(user_record["hashed_password"]):
                return False

            updated_user_ids = users.update(
                {"hashed_password": new_hashed_password},
                query.id == identifier,
            )
            if not updated_user_ids:
                raise RuntimeError("Password update did not affect a user record")

            try:
                tokens.update(
                    {"used_at": datetime.now(timezone.utc).isoformat()},
                    (query.user_id == identifier) & (query.used_at == None),  # noqa: E711
                )
            except Exception:
                # TinyDB has no transaction support. Best effort restore the
                # previous password when token invalidation fails.
                users.update(
                    {"hashed_password": user_record["hashed_password"]},
                    query.id == identifier,
                )
                raise

    return True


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


def update_user_password_and_invalidate_tokens(
    user_id: str | UUID,
    fields: UserUpdate | Mapping[str, Any],
    db_path: str | Path | None = None,
) -> UserRecord | None:
    """Update an administrator-managed password and invalidate reset tokens.

    The password write and token invalidation share the lock used by password
    reset/change operations, preventing a reset token from racing this update.
    """
    identifier = _validated_uuid(user_id)
    if isinstance(fields, UserUpdate):
        updates = fields.model_dump(exclude_unset=True, exclude_none=True)
    else:
        updates = UserUpdate.model_validate(fields).model_dump(
            exclude_unset=True,
            exclude_none=True,
        )
    if "hashed_password" not in updates:
        raise ValueError("A password update is required")
    updates.pop("id", None)
    updates = _json_values(updates)
    if "email" in updates:
        updates["email"] = normalize_email(updates["email"])
    updates["hashed_password"] = UserRecord(
        email="validation@example.com",
        hashed_password=updates["hashed_password"],
    ).hashed_password

    query = Query()
    with _password_reset_database_lock(db_path):
        with _open_auth_database(db_path) as database:
            users = database.table(USERS_TABLE)
            tokens = database.table(PASSWORD_RESET_TOKENS_TABLE)
            existing = users.get(query.id == identifier)
            if existing is None:
                return None
            if "email" in updates and updates["email"] != existing["email"]:
                if users.contains(query.email == updates["email"]):
                    raise ValueError("A user with this email already exists")

            users.update(updates, query.id == identifier)
            try:
                _invalidate_unused_password_reset_tokens(
                    tokens,
                    identifier,
                    datetime.now(timezone.utc).isoformat(),
                )
            except Exception:
                # TinyDB has no transaction support; restore the credential if
                # token invalidation fails so the update is not reported partly.
                users.update(
                    {"hashed_password": existing["hashed_password"]},
                    query.id == identifier,
                )
                raise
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