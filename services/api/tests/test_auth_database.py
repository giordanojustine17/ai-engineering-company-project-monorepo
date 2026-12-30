import json
from uuid import UUID

import pytest

from auth_database import (
    AUTH_DATABASE_PATH,
    create_user,
    delete_user,
    consume_password_reset_token,
    get_password_reset_token,
    get_profile_by_id,
    get_profile_by_user_id,
    get_user_by_email,
    get_user_by_id,
    list_users,
    invalidate_password_reset_tokens,
    store_password_reset_token,
    update_profile,
    update_user,
)
from user_models import ProfileUpdate, UserUpdate


BCRYPT_HASH = "$2b$12$abcdefghijklmnopqrstuuabcdefghijklmnopqrstuu1234567890123"
PROFILE = {"name": "Pat Example", "phone": "555-0100", "address": "Medellín"}


def _create(db_path, email="person@example.com"):
    return create_user(email, BCRYPT_HASH, PROFILE, db_path=db_path)


def test_auth_database_path_is_separate_from_supplier_database():
    assert AUTH_DATABASE_PATH.name == "auth.json"
    assert AUTH_DATABASE_PATH != __import__("database").DEFAULT_DATABASE_PATH


def test_create_user_stores_linked_profile_with_hash_only(tmp_path):
    db_path = tmp_path / "nested" / "auth.json"

    user = create_user(" Person@Example.com ", BCRYPT_HASH, PROFILE, db_path=db_path)
    stored_file = json.loads(db_path.read_text())
    stored_user = next(iter(stored_file["users"].values()))
    profile = get_profile_by_user_id(user.id, db_path)

    assert UUID(user.id)
    assert user.email == "person@example.com"
    assert user.hashed_password == BCRYPT_HASH
    assert "password" not in stored_user
    assert stored_user["hashed_password"] == BCRYPT_HASH
    assert profile is not None
    assert profile.user_id == user.id
    assert profile.name == "Pat Example"
    assert get_profile_by_id(profile.id, db_path) == profile


def test_plaintext_password_cannot_be_persisted(tmp_path):
    with pytest.raises(ValueError, match="encoded password hash"):
        create_user("person@example.com", "plain-text-secret", PROFILE, db_path=tmp_path / "auth.json")


def test_duplicate_email_is_rejected_after_normalization(tmp_path):
    db_path = tmp_path / "auth.json"
    _create(db_path, "Person@Example.com")

    with pytest.raises(ValueError, match="already exists"):
        _create(db_path, " person@example.COM ")
    assert len(list_users(db_path)) == 1


def test_get_user_by_id_email_and_list_users(tmp_path):
    db_path = tmp_path / "auth.json"
    first = _create(db_path)
    second = _create(db_path, "second@example.com")

    assert get_user_by_id(first.id, db_path) == first
    assert get_user_by_email(" PERSON@EXAMPLE.COM ", db_path) == first
    assert get_user_by_id("00000000-0000-0000-0000-000000000000", db_path) is None
    assert get_user_by_email("missing@example.com", db_path) is None
    assert {user.id for user in list_users(db_path)} == {first.id, second.id}


def test_update_user_normalizes_email_rejects_duplicates_and_updates_fields(tmp_path):
    db_path = tmp_path / "auth.json"
    first = _create(db_path)
    _create(db_path, "second@example.com")

    updated = update_user(first.id, UserUpdate(email=" NEW@Example.com ", is_active=False, role="manager"), db_path)
    assert updated.email == "new@example.com"
    assert updated.is_active is False
    assert updated.role == "manager"
    assert get_user_by_email("new@example.com", db_path) == updated

    with pytest.raises(ValueError, match="already exists"):
        update_user(first.id, {"email": "SECOND@example.com"}, db_path)
    assert update_user("00000000-0000-0000-0000-000000000000", {"is_active": False}, db_path) is None


def test_update_user_rejects_plaintext_hash_and_invalid_role(tmp_path):
    db_path = tmp_path / "auth.json"
    user = _create(db_path)

    with pytest.raises(ValueError, match="encoded password hash"):
        update_user(user.id, {"hashed_password": "plaintext"}, db_path)
    with pytest.raises(ValueError, match="role"):
        update_user(user.id, {"role": "owner"}, db_path)


def test_profile_update_is_partial_and_cannot_relink_profile(tmp_path):
    db_path = tmp_path / "auth.json"
    user = _create(db_path)
    profile = get_profile_by_user_id(user.id, db_path)

    updated = update_profile(
        user.id,
        ProfileUpdate(phone="555-0101"),
        db_path,
    )
    assert updated.id == profile.id
    assert updated.user_id == user.id
    assert updated.name == "Pat Example"
    assert updated.phone == "555-0101"
    assert update_profile(user.id, {"name": None}, db_path).name == "Pat Example"
    assert update_profile("00000000-0000-0000-0000-000000000000", {"name": "Nobody"}, db_path) is None


def test_deleting_user_also_deletes_linked_profile(tmp_path):
    db_path = tmp_path / "auth.json"
    user = _create(db_path)

    assert delete_user(user.id, db_path) is True
    assert get_user_by_id(user.id, db_path) is None
    assert get_profile_by_user_id(user.id, db_path) is None
    assert delete_user(user.id, db_path) is False


def test_password_reset_token_usage_persists_after_reopening_database(tmp_path):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    db_path = tmp_path / "auth.json"
    user = _create(db_path)
    token_id = str(uuid4())
    token_hash = "a" * 64
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    store_password_reset_token(token_id, token_hash, user.id, expires_at, db_path)

    assert consume_password_reset_token(token_id, token_hash, db_path=db_path) == user.id

    # The following calls open fresh TinyDB instances, as a later request would.
    saved_record = get_password_reset_token(token_id, token_hash, db_path)
    assert saved_record["used_at"] is not None
    assert consume_password_reset_token(token_id, token_hash, db_path=db_path) is None


def test_reset_token_storage_never_saves_raw_token_and_invalidation_marks_used(tmp_path):
    import hashlib
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    db_path = tmp_path / "auth.json"
    user = _create(db_path)
    token_id = str(uuid4())
    raw_token = "sensitive.jwt.token"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    store_password_reset_token(
        token_id,
        token_hash,
        user.id,
        datetime.now(timezone.utc) + timedelta(minutes=30),
        db_path,
    )

    assert invalidate_password_reset_tokens(user.id, db_path=db_path) == 1
    assert raw_token not in db_path.read_text()
    assert get_password_reset_token(token_id, token_hash, db_path)["used_at"] is not None


def test_concurrent_reset_token_consumption_succeeds_only_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    db_path = tmp_path / "auth.json"
    user = _create(db_path)
    token_id = str(uuid4())
    token_hash = "c" * 64
    store_password_reset_token(
        token_id,
        token_hash,
        user.id,
        datetime.now(timezone.utc) + timedelta(minutes=30),
        db_path,
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: consume_password_reset_token(token_id, token_hash, db_path=db_path),
                range(2),
            )
        )

    assert results.count(user.id) == 1
    assert results.count(None) == 1
