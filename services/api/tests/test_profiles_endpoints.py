import pytest

import auth_database
import security
import routes.profiles as profiles_route
from main import app
from fastapi.testclient import TestClient
from user_models import UserRecord


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    db_path = tmp_path / "profiles-auth.json"
    monkeypatch.setenv("SECRET_KEY", "isolated-profile-endpoint-test-secret")
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", db_path)
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, db_path),
    )

    def make_user(email: str, *, role: str = "user") -> UserRecord:
        return auth_database.create_user(
            email,
            security.hash_password("profile-test-password"),
            {"name": f"{email} Name", "phone": "555-0100", "address": "Test address"},
            role=role,
            db_path=db_path,
        )

    with TestClient(app) as client:
        yield client, make_user, db_path


def _auth(user: UserRecord) -> dict[str, str]:
    return {"Authorization": f"Bearer {security.create_access_token(user.id)}"}


@pytest.fixture

def profiles_client(auth_client):
    client, make_user, db_path = auth_client
    return client, make_user, db_path


def test_get_profile_me_returns_authenticated_users_profile(profiles_client):
    client, make_user, _ = profiles_client
    user = make_user("profile@example.com")

    response = client.get("/profiles/me", headers=_auth(user))

    assert response.status_code == 200
    profile = response.json()
    assert profile["user_id"] == user.id
    assert profile["name"] == "profile@example.com Name"
    assert profile["phone"] == "555-0100"
    assert profile["address"] == "Test address"


def test_put_profile_me_updates_fields_and_preserves_omitted_fields(profiles_client):
    client, make_user, _ = profiles_client
    user = make_user("update-profile@example.com")

    response = client.put(
        "/profiles/me",
        json={"name": "Updated Name"},
        headers=_auth(user),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Name"
    assert response.json()["phone"] == "555-0100"
    assert response.json()["address"] == "Test address"


def test_put_profile_me_supports_multiple_partial_updates(profiles_client):
    client, make_user, _ = profiles_client
    user = make_user("partial-profile@example.com")

    first = client.put(
        "/profiles/me",
        json={"phone": "555-0199"},
        headers=_auth(user),
    )
    second = client.put(
        "/profiles/me",
        json={"address": "New address"},
        headers=_auth(user),
    )

    assert first.status_code == 200
    assert first.json()["name"] == "partial-profile@example.com Name"
    assert first.json()["phone"] == "555-0199"
    assert second.status_code == 200
    assert second.json()["name"] == "partial-profile@example.com Name"
    assert second.json()["phone"] == "555-0199"
    assert second.json()["address"] == "New address"


@pytest.mark.parametrize("headers", [None, {"Authorization": "Bearer invalid.jwt.token"}])
def test_profile_endpoints_require_valid_jwt(profiles_client, headers):
    client, make_user, _ = profiles_client
    user = make_user("secure-profile@example.com")
    request_headers = headers or {}

    get_response = client.get("/profiles/me", headers=request_headers)
    put_response = client.put(
        "/profiles/me", json={"name": "Should not update"}, headers=request_headers
    )

    assert get_response.status_code == 401
    assert put_response.status_code == 401
    assert get_response.headers["www-authenticate"] == "Bearer"
    assert put_response.headers["www-authenticate"] == "Bearer"
    assert auth_database.get_profile_by_user_id(user.id).name == "secure-profile@example.com Name"


def test_profile_me_cannot_target_another_users_profile(profiles_client):
    client, make_user, _ = profiles_client
    first = make_user("first-profile@example.com")
    second = make_user("second-profile@example.com")

    response = client.put(
        "/profiles/me",
        json={"name": "Attempted change", "user_id": second.id},
        headers=_auth(first),
    )

    assert response.status_code == 422
    assert auth_database.get_profile_by_user_id(second.id).name == "second-profile@example.com Name"


@pytest.mark.parametrize(
    "unauthorized_fields",
    [
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"user_id": "00000000-0000-0000-0000-000000000000"},
        {"email": "attacker@example.com"},
        {"password": "new-password"},
        {"role": "admin"},
        {"hashed_password": "$2b$12$abcdefghijklmnopqrstuuabcdefghijklmnopqrstuu1234567890123"},
    ],
)
def test_profile_update_rejects_non_profile_fields(profiles_client, unauthorized_fields):
    client, make_user, _ = profiles_client
    user = make_user("strict-profile@example.com")

    response = client.put(
        "/profiles/me", json=unauthorized_fields, headers=_auth(user)
    )

    assert response.status_code == 422
    assert auth_database.get_profile_by_user_id(user.id).name == "strict-profile@example.com Name"


def test_profile_data_matches_auth_me(profiles_client):
    client, make_user, _ = profiles_client
    user = make_user("consistent-profile@example.com")
    headers = _auth(user)
    client.put(
        "/profiles/me",
        json={"name": "Consistent Name", "address": "Consistent Address"},
        headers=headers,
    )

    profile_response = client.get("/profiles/me", headers=headers)
    auth_me_response = client.get("/auth/me", headers=headers)

    assert profile_response.status_code == 200
    assert auth_me_response.status_code == 200
    assert auth_me_response.json()["profile"] == profile_response.json()


def test_get_profile_me_returns_404_when_linked_profile_missing(profiles_client, monkeypatch):
    client, make_user, _ = profiles_client
    user = make_user("missing-profile@example.com")
    monkeypatch.setattr(profiles_route, "get_profile_by_user_id", lambda user_id: None)

    response = client.get("/profiles/me", headers=_auth(user))

    assert response.status_code == 404
