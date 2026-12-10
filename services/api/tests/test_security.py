from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jose import jwt
import pytest

import auth_database
import security
from user_models import UserRecord


TEST_SECRET = "isolated-test-secret-that-is-not-used-outside-tests"


@pytest.fixture

def auth_test_context(tmp_path, monkeypatch):
    db_path = tmp_path / "auth-test.json"
    monkeypatch.setenv("SECRET_KEY", TEST_SECRET)
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, db_path),
    )

    user = auth_database.create_user(
        "security@example.com",
        security.hash_password("correct horse battery staple"),
        {"name": "Security Test", "phone": "555-0100", "address": "Test address"},
        db_path=db_path,
    )

    app = FastAPI()

    @app.get("/protected")
    async def protected(current_user: UserRecord = Depends(security.get_current_user)):
        return {"id": current_user.id, "email": current_user.email}

    return TestClient(app), db_path, user


def test_hash_password_and_verify_correct_or_incorrect_password():
    password = "correct horse battery staple"
    hashed_password = security.hash_password(password)

    assert hashed_password != password
    assert hashed_password.startswith("$2b$")
    assert security.verify_password(password, hashed_password)
    assert not security.verify_password("incorrect", hashed_password)
    assert not security.verify_password("incorrect", "not-a-hash")


def test_create_access_token_has_uuid_subject_and_expiration(auth_test_context):
    _, _, user = auth_test_context

    token = security.create_access_token(user.id)
    claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])

    assert claims["sub"] == user.id
    assert UUID(claims["sub"])
    assert isinstance(claims["exp"], int)


def test_valid_access_token_resolves_current_user(auth_test_context):
    client, _, user = auth_test_context
    token = security.create_access_token(user.id)

    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    assert response.json() == {"id": user.id, "email": user.email}


@pytest.mark.parametrize("token_kind", ["expired", "tampered", "malformed"])
def test_invalid_access_tokens_are_rejected_with_bearer_header(auth_test_context, token_kind):
    client, _, user = auth_test_context
    if token_kind == "expired":
        token = jwt.encode(
            {"sub": user.id, "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
            TEST_SECRET,
            algorithm="HS256",
        )
    elif token_kind == "tampered":
        token = security.create_access_token(user.id) + "tampered"
    else:
        token = "not-a-jwt"

    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_missing_credentials_are_rejected_with_bearer_header(auth_test_context):
    client, _, _ = auth_test_context

    response = client.get("/protected")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_deleted_user_token_is_rejected(auth_test_context):
    client, db_path, user = auth_test_context
    token = security.create_access_token(user.id)
    assert auth_database.delete_user(user.id, db_path)

    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_inactive_user_token_is_rejected(auth_test_context):
    client, db_path, user = auth_test_context
    token = security.create_access_token(user.id)
    auth_database.update_user(user.id, {"is_active": False}, db_path)

    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_token_creation_requires_secret_and_expiration_configuration(auth_test_context, monkeypatch):
    _, _, user = auth_test_context
    monkeypatch.delenv("SECRET_KEY")

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        security.create_access_token(user.id)


def test_token_default_expiration_is_thirty_minutes(auth_test_context, monkeypatch):
    _, _, user = auth_test_context
    monkeypatch.delenv("ACCESS_TOKEN_EXPIRE_MINUTES")

    token = security.create_access_token(user.id)
    claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
    remaining = claims["exp"] - int(datetime.now(timezone.utc).timestamp())

    assert 29 * 60 <= remaining <= 30 * 60
