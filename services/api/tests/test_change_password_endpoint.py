import pytest

import security
from auth_test_helpers import _auth


def test_change_password_updates_authenticated_user_and_invalidates_reset_tokens(
    auth_client,
):
    client, make_user, _ = auth_client
    user = make_user("change-password@example.com", password="old-password")
    reset_token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/change-password",
        json={
            "current_password": "old-password",
            "new_password": "new-password",
        },
        headers=_auth(user),
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Password changed successfully."}
    assert "old-password" not in response.text
    assert "new-password" not in response.text
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "new-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "old-password"}
    ).status_code == 401
    assert security.validate_password_reset_token(reset_token) is None


@pytest.mark.parametrize("password", ["a" * 72, "é" * 36])
def test_change_password_accepts_passwords_at_72_utf8_bytes(auth_client, password):
    client, make_user, _ = auth_client
    user = make_user("change-boundary@example.com", password="old-password")

    response = client.post(
        "/auth/change-password",
        json={"current_password": "old-password", "new_password": password},
        headers=_auth(user),
    )

    assert response.status_code == 200
    assert client.post(
        "/auth/login", json={"email": user.email, "password": password}
    ).status_code == 200


@pytest.mark.parametrize(
    ("field", "password"),
    [("new_password", "a" * 73), ("current_password", "é" * 37)],
)
def test_change_password_rejects_oversized_password_without_echoing_it(
    auth_client, field, password
):
    client, make_user, _ = auth_client
    user = make_user("change-too-long@example.com", password="old-password")
    payload = {
        "current_password": "old-password",
        "new_password": "new-password",
    }
    payload[field] = password

    response = client.post(
        "/auth/change-password", json=payload, headers=_auth(user)
    )

    assert response.status_code == 422
    assert password not in response.text


def test_change_password_rejects_incorrect_current_password(auth_client):
    client, make_user, _ = auth_client
    user = make_user("wrong-current@example.com", password="actual-password")
    reset_token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/change-password",
        json={"current_password": "wrong-password",
              "new_password": "new-password"},
        headers=_auth(user),
    )

    assert response.status_code == 400
    assert security.validate_password_reset_token(reset_token) == user.id
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "actual-password"}
    ).status_code == 200


@pytest.mark.parametrize("authorization", [None, "Bearer invalid-token"])
def test_change_password_requires_valid_access_token(auth_client, authorization):
    client, make_user, _ = auth_client
    user = make_user("protected-change@example.com")
    headers = {"Authorization": authorization} if authorization else {}

    response = client.post(
        "/auth/change-password",
        json={"current_password": "password-123",
              "new_password": "new-password"},
        headers=headers,
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_change_password_rejects_reset_token_as_authentication(auth_client):
    client, make_user, _ = auth_client
    user = make_user("reset-token-auth@example.com")
    reset_token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/change-password",
        json={"current_password": "password-123",
              "new_password": "new-password"},
        headers={"Authorization": f"Bearer {reset_token}"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"current_password": "password-123", "new_password": ""},
        {"current_password": "password-123"},
    ],
)
def test_change_password_rejects_invalid_new_password_without_echoing_secrets(
    auth_client, payload
):
    client, make_user, _ = auth_client
    user = make_user("invalid-new-password@example.com")

    response = client.post(
        "/auth/change-password", json=payload, headers=_auth(user)
    )

    assert response.status_code == 422
    assert "password-123" not in response.text
    assert "new-password" not in response.text


def test_change_password_rejects_unsupported_content_type(auth_client):
    client, make_user, _ = auth_client
    user = make_user("unsupported-content-type@example.com")

    response = client.post(
        "/auth/change-password",
        content='{"current_password":"password-123","new_password":"new-password"}',
        headers={
            **_auth(user),
            "content-type": "text/plain",
        },
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Use a JSON request body."


def test_change_password_does_not_change_another_users_password(auth_client):
    client, make_user, _ = auth_client
    authenticated_user = make_user(
        "self@example.com", password="self-password")
    other_user = make_user(
        "other-account@example.com", password="other-password"
    )

    response = client.post(
        "/auth/change-password",
        json={"current_password": "other-password",
              "new_password": "attacker-password"},
        headers=_auth(authenticated_user),
    )

    assert response.status_code == 400
    assert client.post(
        "/auth/login",
        json={"email": other_user.email, "password": "other-password"},
    ).status_code == 200


def test_failed_change_password_update_returns_safe_error(auth_client, monkeypatch):
    client, make_user, _ = auth_client
    user = make_user(
        "change-update-failure@example.com", password="old-password"
    )
    reset_token = security.create_password_reset_token(user.id)

    def fail_update(*_args, **_kwargs):
        raise RuntimeError("private storage details")

    monkeypatch.setattr(security, "change_stored_user_password", fail_update)
    response = client.post(
        "/auth/change-password",
        json={"current_password": "old-password",
              "new_password": "new-password"},
        headers=_auth(user),
    )

    assert response.status_code == 500
    assert "private storage details" not in response.text
    assert "old-password" not in response.text
    assert "new-password" not in response.text
    assert security.validate_password_reset_token(reset_token) == user.id
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "old-password"}
    ).status_code == 200
