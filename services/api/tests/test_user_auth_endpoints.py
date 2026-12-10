from uuid import UUID

from fastapi.testclient import TestClient
import pytest

import auth_database
import security
from main import app
from user_models import UserRecord


@pytest.fixture

def auth_client(tmp_path, monkeypatch):
    db_path = tmp_path / "auth.json"
    monkeypatch.setenv("SECRET_KEY", "isolated-endpoint-test-secret")
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", db_path)
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, db_path),
    )

    def make_user(email: str, *, role: str = "user", password: str = "password-123") -> UserRecord:
        return auth_database.create_user(
            email,
            security.hash_password(password),
            {"name": f"{email} Name", "phone": "555-0100", "address": "Test address"},
            role=role,
            db_path=db_path,
        )

    with TestClient(app) as client:
        yield client, make_user, db_path


def _auth(user: UserRecord) -> dict[str, str]:
    return {"Authorization": f"Bearer {security.create_access_token(user.id)}"}


def test_registration_creates_user_profile_and_never_returns_hash(auth_client):
    client, _, db_path = auth_client
    response = client.post(
        "/users",
        json={"email": " New@Example.com ", "password": "secret", "name": "New User"},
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


def test_registration_rejects_privilege_fields_and_duplicate_email(auth_client):
    client, make_user, _ = auth_client
    make_user("existing@example.com")

    escalated = client.post(
        "/users",
        json={"email": "new@example.com", "password": "secret", "role": "admin"},
    )
    duplicate = client.post(
        "/users",
        json={"email": "EXISTING@example.com", "password": "secret"},
    )

    assert escalated.status_code == 422
    assert duplicate.status_code == 409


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
    assert UUID(security.jwt.decode(token, "isolated-endpoint-test-secret", algorithms=["HS256"])["sub"]) == UUID(user.id)


@pytest.mark.parametrize(
    ("email", "password", "inactive"),
    [("missing@example.com", "wrong", False), ("known@example.com", "wrong", False), ("known@example.com", "correct", True)],
)
def test_login_rejects_invalid_or_inactive_user(auth_client, email, password, inactive):
    client, make_user, db_path = auth_client
    user = make_user("known@example.com", password="correct")
    if inactive:
        auth_database.update_user(user.id, {"is_active": False}, db_path)

    response = client.post("/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_auth_me_includes_profile_and_never_hash(auth_client):
    client, make_user, _ = auth_client
    user = make_user("me@example.com")

    response = client.get("/auth/me", headers=_auth(user))

    assert response.status_code == 200
    assert response.json()["profile"]["name"] == "me@example.com Name"
    assert "hashed_password" not in response.json()


def test_user_list_is_admin_only_and_responses_are_public(auth_client):
    client, make_user, _ = auth_client
    regular = make_user("regular@example.com")
    admin = make_user("admin@example.com", role="admin")

    assert client.get("/users", headers=_auth(regular)).status_code == 403
    response = client.get("/users", headers=_auth(admin))

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert all("hashed_password" not in user for user in response.json())


def test_owner_or_admin_access_and_cross_user_forbidden(auth_client):
    client, make_user, _ = auth_client
    first = make_user("first@example.com")
    second = make_user("second@example.com")
    admin = make_user("admin@example.com", role="admin")

    assert client.get(f"/users/{first.id}", headers=_auth(first)).status_code == 200
    assert client.get(f"/users/{second.id}", headers=_auth(first)).status_code == 403
    assert client.get(f"/users/{second.id}", headers=_auth(admin)).status_code == 200
    assert client.get(f"/users/{second.id}").status_code == 401


def test_user_update_password_hashing_role_access_and_email_conflict(auth_client):
    client, make_user, _ = auth_client
    owner = make_user("owner@example.com", password="old-password")
    another = make_user("another@example.com")
    admin = make_user("admin@example.com", role="admin")

    escalation = client.put(f"/users/{owner.id}", json={"role": "admin"}, headers=_auth(owner))
    changed_password = client.put(
        f"/users/{owner.id}", json={"password": "new-password"}, headers=_auth(owner)
    )
    conflict = client.put(
        f"/users/{owner.id}", json={"email": another.email}, headers=_auth(owner)
    )
    admin_role_change = client.put(
        f"/users/{owner.id}", json={"role": "manager"}, headers=_auth(admin)
    )

    assert escalation.status_code == 403
    assert changed_password.status_code == 200
    assert "hashed_password" not in changed_password.json()
    assert conflict.status_code == 409
    assert admin_role_change.status_code == 200
    assert client.post(
        "/auth/login", json={"email": owner.email, "password": "old-password"}
    ).status_code == 401
    assert client.post(
        "/auth/login", json={"email": owner.email, "password": "new-password"}
    ).status_code == 200


def test_user_delete_is_owner_or_admin_and_cascades_profile(auth_client):
    client, make_user, db_path = auth_client
    owner = make_user("owner@example.com")
    other = make_user("other@example.com")

    forbidden = client.delete(f"/users/{owner.id}", headers=_auth(other))
    deleted = client.delete(f"/users/{owner.id}", headers=_auth(owner))

    assert forbidden.status_code == 403
    assert deleted.status_code == 204
    assert auth_database.get_user_by_id(owner.id, db_path) is None
    assert auth_database.get_profile_by_user_id(owner.id, db_path) is None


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


def test_login_openapi_documents_json_and_oauth2_form_request_bodies(auth_client):
    client, _, _ = auth_client

    operation = client.get("/openapi.json").json()["paths"]["/auth/login"]["post"]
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


def test_all_other_user_profile_and_auth_routes_require_authentication(auth_client):
    client, make_user, _ = auth_client
    user = make_user("protected@example.com")
    requests = [
        ("get", "/users", None),
        ("get", f"/users/{user.id}", None),
        ("put", f"/users/{user.id}", {"email": "updated@example.com"}),
        ("delete", f"/users/{user.id}", None),
        ("get", "/auth/me", None),
        ("get", "/profiles/me", None),
        ("put", "/profiles/me", {"name": "Unauthenticated"}),
    ]

    for method, path, payload in requests:
        response = (
            getattr(client, method)(path, json=payload)
            if payload is not None
            else getattr(client, method)(path)
        )
        assert response.status_code == 401, f"{method.upper()} {path} was not protected"
        assert response.headers["www-authenticate"] == "Bearer"
