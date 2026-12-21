from uuid import UUID

import pytest

import auth_database
import security


@pytest.mark.parametrize("as_form", [False, True])
def test_login_supports_json_and_oauth2_form(auth_client, as_form):
    client, make_user, _ = auth_client
    user = make_user("login@example.com", password="correct-password")
    if as_form:
        response = client.post(
            "/auth/login",
            data={"username": user.email, "password": "correct-password"},
        )
    else:
        response = client.post(
            "/auth/login",
            json={"email": user.email, "password": "correct-password"},
        )

    assert response.status_code == 200
    token = response.json()["access_token"]
    assert response.json()["token_type"] == "bearer"
    assert UUID(
        security.jwt.decode(
            token, "isolated-endpoint-test-secret", algorithms=["HS256"]
        )["sub"]
    ) == UUID(user.id)


@pytest.mark.parametrize(
    ("email", "password", "inactive"),
    [
        ("missing@example.com", "wrong", False),
        ("known@example.com", "wrong", False),
        ("known@example.com", "correct", True),
    ],
)
def test_login_rejects_invalid_or_inactive_user(auth_client, email, password, inactive):
    client, make_user, db_path = auth_client
    user = make_user("known@example.com", password="correct")
    if inactive:
        auth_database.update_user(user.id, {"is_active": False}, db_path)

    response = client.post(
        "/auth/login", json={"email": email, "password": password}
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("as_form", [False, True])
def test_login_rejects_oversized_password_safely(auth_client, as_form):
    client, make_user, _ = auth_client
    password = "secret-" * 11
    make_user("long-login@example.com", password="stored-password")

    if as_form:
        response = client.post(
            "/auth/login", data={"username": "long-login@example.com", "password": password}
        )
    else:
        response = client.post(
            "/auth/login", json={"email": "long-login@example.com", "password": password}
        )

    assert response.status_code == 401
    assert password not in response.text


def test_login_rejects_unsupported_content_type(auth_client):
    client, _, _ = auth_client

    response = client.post(
        "/auth/login",
        content='{"email":"user@example.com","password":"secret"}',
        headers={"content-type": "text/plain"},
    )

    assert response.status_code == 415
    assert response.json()["detail"] == "Use JSON or form-encoded credentials"


def test_login_openapi_documents_json_and_oauth2_form_request_bodies(auth_client):
    client, _, _ = auth_client

    operation = client.get(
        "/openapi.json").json()["paths"]["/auth/login"]["post"]
    request_body = operation["requestBody"]
    content = request_body["content"]

    assert request_body["required"] is True
    assert "application/json" in content
    assert "application/x-www-form-urlencoded" in content
    assert "multipart/form-data" in content

    json_schema = content["application/json"]["schema"]
    assert json_schema["required"] == ["email", "password"]
    assert set(json_schema["properties"]) == {"email", "password"}
    form_schema = content["application/x-www-form-urlencoded"]["schema"]
    assert form_schema["required"] == ["username", "password"]
