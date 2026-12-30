import pytest

import auth_database


def test_registration_creates_user_profile_and_never_returns_hash(auth_client):
    client, _, db_path = auth_client
    response = client.post(
        "/users",
        json={"email": " New@Example.com ",
              "password": "secret", "name": "New User"},
    )

    assert response.status_code == 201
    user = response.json()
    assert user["email"] == "new@example.com"
    assert user["role"] == "user"
    assert "hashed_password" not in user
    assert "password" not in user
    profile = auth_database.get_profile_by_user_id(user["id"], db_path)
    assert profile.name == "New User"
    assert profile.phone is None


@pytest.mark.parametrize("password", ["a" * 73, "🔒" * 19])
def test_registration_rejects_oversized_password_without_echoing_it(auth_client, password):
    client, _, _ = auth_client

    response = client.post(
        "/users", json={"email": "too-long@example.com", "password": password}
    )

    assert response.status_code == 422
    assert password not in response.text


def test_registration_rejects_privilege_fields_and_duplicate_email(auth_client):
    client, make_user, _ = auth_client
    make_user("existing@example.com")

    escalated = client.post(
        "/users",
        json={"email": "new@example.com",
              "password": "secret", "role": "admin"},
    )
    duplicate = client.post(
        "/users",
        json={"email": "EXISTING@example.com", "password": "secret"},
    )

    assert escalated.status_code == 422
    assert duplicate.status_code == 409


def test_registration_and_login_remain_public(auth_client):
    client, _, _ = auth_client

    registration = client.post(
        "/users",
        json={"email": "public@example.com", "password": "public-password"},
    )
    login = client.post(
        "/auth/login",
        json={"email": "public@example.com", "password": "public-password"},
    )

    assert registration.status_code == 201
    assert login.status_code == 200
