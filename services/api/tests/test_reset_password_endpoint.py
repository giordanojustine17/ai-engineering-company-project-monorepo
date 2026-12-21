from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import pytest

import security


def test_reset_password_updates_password_and_invalidates_other_tokens(auth_client):
    client, make_user, _ = auth_client
    user = make_user("reset-flow@example.com", password="old-password")
    token = security.create_password_reset_token(user.id)
    other_token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "new-password"},
    )

    assert response.status_code == 200
    assert response.json() == {"message": "Password reset successfully."}
    assert token not in response.text
    assert "new-password" not in response.text
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "new-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": user.email, "password": "old-password"}
    ).status_code == 401
    assert security.validate_password_reset_token(other_token) is None


@pytest.mark.parametrize("password", ["a" * 72, "é" * 36])
def test_reset_password_accepts_passwords_at_72_utf8_bytes(auth_client, password):
    client, make_user, _ = auth_client
    user = make_user("reset-boundary@example.com")
    token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/reset-password", json={"token": token, "new_password": password}
    )

    assert response.status_code == 200
    assert client.post(
        "/auth/login", json={"email": user.email, "password": password}
    ).status_code == 200


@pytest.mark.parametrize("password", ["a" * 73, "é" * 37])
def test_reset_password_rejects_oversized_password_without_echoing_it(auth_client, password):
    client, make_user, _ = auth_client
    user = make_user("reset-too-long@example.com")
    token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/reset-password", json={"token": token, "new_password": password}
    )

    assert response.status_code == 422
    assert password not in response.text
    assert token not in response.text
    assert security.validate_password_reset_token(token) == user.id


@pytest.mark.parametrize("token_kind", ["expired", "invalid", "tampered", "used", "access"])
def test_reset_password_rejects_invalid_reset_tokens(auth_client, token_kind):
    client, make_user, _ = auth_client
    user = make_user("invalid-reset@example.com")
    if token_kind == "expired":
        token = security.jwt.encode(
            {
                "sub": user.id,
                "jti": "1bd0c3fd-201f-4e19-80d1-175b9c0ee32d",
                "purpose": security.PASSWORD_RESET_TOKEN_PURPOSE,
                "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
            },
            "isolated-endpoint-test-secret",
            algorithm="HS256",
        )
    elif token_kind == "invalid":
        token = "not-a-jwt"
    elif token_kind == "tampered":
        token = security.create_password_reset_token(user.id) + "tampered"
    elif token_kind == "used":
        token = security.create_password_reset_token(user.id)
        assert security.consume_password_reset_token(token) == user.id
    else:
        token = security.create_access_token(user.id)

    response = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "new-password"},
    )

    assert response.status_code == 400
    assert token not in response.text
    assert "new-password" not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {"token": "placeholder", "new_password": ""},
        {"token": "placeholder"},
    ],
)
def test_reset_password_rejects_invalid_new_password(auth_client, payload):
    client, make_user, _ = auth_client
    user = make_user("short-password@example.com")
    token = security.create_password_reset_token(user.id)

    response = client.post(
        "/auth/reset-password",
        json={**payload, "token": token},
    )

    assert response.status_code == 422
    assert token not in response.text
    assert response.json()["detail"] == "Invalid password reset request."
    assert security.validate_password_reset_token(token) == user.id


def test_reset_password_rejects_unsupported_content_type(auth_client):
    client, _, _ = auth_client

    response = client.post(
        "/auth/reset-password",
        content='{"token":"not-used","new_password":"secret"}',
        headers={"content-type": "text/plain"},
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Use a JSON request body."


def test_concurrent_reset_requests_cannot_both_succeed(auth_client):
    client, make_user, _ = auth_client
    user = make_user("concurrent-reset@example.com")
    token = security.create_password_reset_token(user.id)
    payload = {"token": token, "new_password": "concurrent-new-password"}

    def submit_reset():
        return client.post("/auth/reset-password", json=payload).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(lambda _: submit_reset(), range(2)))

    assert sorted(statuses) == [200, 400]


def test_failed_password_update_returns_safe_error_and_preserves_token(
    auth_client, monkeypatch
):
    client, make_user, _ = auth_client
    user = make_user("failed-update@example.com")
    token = security.create_password_reset_token(user.id)

    def fail_update(*_args, **_kwargs):
        raise RuntimeError("private database details")

    monkeypatch.setattr(
        security, "complete_stored_password_reset", fail_update)
    response = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "new-password"},
    )

    assert response.status_code == 500
    assert "private database details" not in response.text
    assert token not in response.text
    assert security.validate_password_reset_token(token) == user.id
