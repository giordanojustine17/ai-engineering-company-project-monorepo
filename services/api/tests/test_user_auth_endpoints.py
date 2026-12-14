from urllib.parse import parse_qs, urlsplit
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

import auth_database
import security
import routes.auth as auth_routes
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


def test_user_update_rejects_owner_password_change_but_preserves_profile_updates(auth_client):
    client, make_user, db_path = auth_client
    owner = make_user("owner@example.com", password="old-password")
    another = make_user("another@example.com")
    admin = make_user("admin@example.com", role="admin")

    escalation = client.put(f"/users/{owner.id}", json={"role": "admin"}, headers=_auth(owner))
    password_update = client.put(
        f"/users/{owner.id}", json={"password": "new-password"}, headers=_auth(owner)
    )
    conflict = client.put(
        f"/users/{owner.id}", json={"email": another.email}, headers=_auth(owner)
    )
    profile_update = client.put(
        f"/users/{owner.id}", json={"email": "updated-owner@example.com"}, headers=_auth(owner)
    )
    admin_role_change = client.put(
        f"/users/{owner.id}", json={"role": "manager"}, headers=_auth(admin)
    )

    assert escalation.status_code == 403
    assert password_update.status_code == 403
    assert "POST /auth/change-password" in password_update.json()["detail"]
    assert conflict.status_code == 409
    assert profile_update.status_code == 200
    assert profile_update.json()["email"] == "updated-owner@example.com"
    assert admin_role_change.status_code == 200
    assert auth_database.get_user_by_id(owner.id, db_path).role == "manager"
    assert client.post(
        "/auth/login", json={"email": "updated-owner@example.com", "password": "old-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": "updated-owner@example.com", "password": "new-password"}
    ).status_code == 401


def test_admin_password_update_hashes_password_and_invalidates_reset_tokens(auth_client):
    client, make_user, _ = auth_client
    target = make_user("admin-managed@example.com", password="old-password")
    admin = make_user("password-admin@example.com", role="admin")
    reset_token = security.create_password_reset_token(target.id)

    response = client.put(
        f"/users/{target.id}",
        json={"password": "admin-set-password"},
        headers=_auth(admin),
    )

    assert response.status_code == 200
    assert "hashed_password" not in response.json()
    assert security.validate_password_reset_token(reset_token) is None
    assert client.post(
        "/auth/login", json={"email": target.email, "password": "admin-set-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": target.email, "password": "old-password"}
    ).status_code == 401


def test_admin_cannot_change_own_password_through_user_update(auth_client):
    client, make_user, db_path = auth_client
    admin = make_user("admin-self-update@example.com", role="admin", password="old-password")

    response = client.put(
        f"/users/{admin.id}",
        json={"password": "new-password"},
        headers=_auth(admin),
    )

    assert response.status_code == 403
    assert "POST /auth/change-password" in response.json()["detail"]
    stored_user = auth_database.get_user_by_id(admin.id, db_path)
    assert stored_user is not None
    assert security.verify_password("old-password", stored_user.hashed_password)
    assert not security.verify_password("new-password", stored_user.hashed_password)
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "old-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "new-password"}
    ).status_code == 401


def test_admin_changes_own_password_through_secure_endpoint_with_current_password(
    auth_client,
):
    client, make_user, _ = auth_client
    admin = make_user("admin-secure-change@example.com", role="admin", password="old-password")

    rejected = client.post(
        "/auth/change-password",
        json={"current_password": "wrong-password", "new_password": "new-password"},
        headers=_auth(admin),
    )
    assert rejected.status_code == 400
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "old-password"}
    ).status_code == 200

    accepted = client.post(
        "/auth/change-password",
        json={"current_password": "old-password", "new_password": "new-password"},
        headers=_auth(admin),
    )

    assert accepted.status_code == 200
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "new-password"}
    ).status_code == 200
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "old-password"}
    ).status_code == 401


def test_user_update_rejects_oversized_password_without_echoing_it(auth_client):
    client, make_user, _ = auth_client
    user = make_user("update-too-long@example.com")
    password = "update-secret-" * 6

    response = client.put(
        f"/users/{user.id}", json={"password": password}, headers=_auth(user)
    )

    assert response.status_code == 422
    assert password not in response.text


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
        (
            "post",
            "/auth/change-password",
            {"current_password": "old", "new_password": "new"},
        ),
    ]

    for method, path, payload in requests:
        response = (
            getattr(client, method)(path, json=payload)
            if payload is not None
            else getattr(client, method)(path)
        )
        assert response.status_code == 401, f"{method.upper()} {path} was not protected"
        assert response.headers["www-authenticate"] == "Bearer"


def test_forgot_password_sends_reset_link_for_registered_email(auth_client, monkeypatch):
    client, make_user, _ = auth_client
    user = make_user("reset@example.com")
    captured = {}

    def capture_email(recipient, reset_link):
        captured["recipient"] = recipient
        captured["reset_link"] = reset_link

    monkeypatch.setenv("PASSWORD_RESET_FRONTEND_URL", "https://accounts.example.test/")
    monkeypatch.setattr(auth_routes, "send_password_recovery_email", capture_email)

    response = client.post("/auth/forgot-password", json={"email": " RESET@EXAMPLE.COM "})

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
    assert captured["recipient"] == user.email
    parsed = urlsplit(captured["reset_link"])
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.example.test"
    assert parsed.path == "/reset-password"
    token = parse_qs(parsed.query)["token"][0]
    assert security.validate_password_reset_token(token) == user.id
    assert token not in response.text


def test_forgot_password_returns_same_confirmation_for_unknown_email(auth_client, monkeypatch):
    client, _, _ = auth_client
    delivery_calls = []
    monkeypatch.setattr(
        auth_routes,
        "send_password_recovery_email",
        lambda *args: delivery_calls.append(args),
    )

    response = client.post(
        "/auth/forgot-password", json={"email": "nobody@example.com"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
    assert delivery_calls == []


@pytest.mark.parametrize("email", ["not-an-email", "missing-at.example.com", "a@b"])
def test_forgot_password_rejects_invalid_email_format(auth_client, email):
    client, _, _ = auth_client

    response = client.post("/auth/forgot-password", json={"email": email})

    assert response.status_code == 422


def test_forgot_password_delivery_failure_keeps_generic_response_and_logs_safely(
    auth_client, monkeypatch, caplog
):
    client, make_user, _ = auth_client
    make_user("delivery-failure@example.com")
    secretish_error = (
        "provider failure private-reset-token customer@example.com "
        "https://example.test/reset?token=hidden"
    )

    def fail_delivery(_recipient, _reset_link):
        raise RuntimeError(secretish_error)

    monkeypatch.setattr(auth_routes, "send_password_recovery_email", fail_delivery)

    response = client.post(
        "/auth/forgot-password", json={"email": "delivery-failure@example.com"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
    assert secretish_error not in response.text
    assert "stage=email_delivery" in caplog.text
    assert "category=delivery_failure" in caplog.text
    assert "delivery-failure@example.com" not in caplog.text
    assert "customer@example.com" not in caplog.text
    assert "private-reset-token" not in caplog.text
    assert "https://example.test/reset?token=hidden" not in caplog.text


def test_forgot_password_logs_safe_resend_failure_metadata(auth_client, monkeypatch, caplog):
    from email_service import EmailDeliveryError

    client, make_user, _ = auth_client
    make_user("provider-failure@example.com")

    def fail_delivery(_recipient, _reset_link):
        raise EmailDeliveryError(
            category="authentication_rejected",
            status_code=401,
            sdk_exception_type="ResendError",
        )

    monkeypatch.setattr(auth_routes, "send_password_recovery_email", fail_delivery)
    response = client.post(
        "/auth/forgot-password", json={"email": "provider-failure@example.com"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
    assert "category=authentication_rejected" in caplog.text
    assert "sdk_exception=ResendError" in caplog.text
    assert "provider_status=401" in caplog.text
    assert "provider-failure@example.com" not in caplog.text


def test_forgot_password_rejects_untrusted_reset_frontend_url(
    auth_client, monkeypatch, caplog
):
    client, make_user, _ = auth_client
    make_user("bad-url@example.com")
    delivery_calls = []
    monkeypatch.setenv("PASSWORD_RESET_FRONTEND_URL", "javascript:alert(1)")
    monkeypatch.setattr(
        auth_routes,
        "send_password_recovery_email",
        lambda *args: delivery_calls.append(args),
    )

    response = client.post("/auth/forgot-password", json={"email": "bad-url@example.com"})

    assert response.status_code == 200
    assert delivery_calls == []
    assert "stage=reset_url_construction" in caplog.text
    assert "javascript:alert(1)" not in caplog.text


def test_forgot_password_uses_configured_frontend_url(auth_client, monkeypatch):
    client, make_user, _ = auth_client
    make_user("configured-url@example.com")
    captured = {}
    monkeypatch.setenv(
        "PASSWORD_RESET_FRONTEND_URL", "https://frontend.example.test/app/"
    )
    monkeypatch.setattr(
        auth_routes,
        "send_password_recovery_email",
        lambda _recipient, reset_link: captured.setdefault("url", reset_link),
    )

    response = client.post(
        "/auth/forgot-password", json={"email": "configured-url@example.com"}
    )

    assert response.status_code == 200
    parsed = urlsplit(captured["url"])
    assert parsed.scheme == "https"
    assert parsed.netloc == "frontend.example.test"
    assert parsed.path == "/app/reset-password"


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


@pytest.mark.parametrize("payload", [{"token": "placeholder", "new_password": ""}, {"token": "placeholder"}])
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

    monkeypatch.setattr(security, "complete_stored_password_reset", fail_update)
    response = client.post(
        "/auth/reset-password",
        json={"token": token, "new_password": "new-password"},
    )

    assert response.status_code == 500
    assert "private database details" not in response.text
    assert token not in response.text
    assert security.validate_password_reset_token(token) == user.id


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
    payload = {"current_password": "old-password", "new_password": "new-password"}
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
        json={"current_password": "wrong-password", "new_password": "new-password"},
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
        json={"current_password": "password-123", "new_password": "new-password"},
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
        json={"current_password": "password-123", "new_password": "new-password"},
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


def test_change_password_does_not_change_another_users_password(auth_client):
    client, make_user, _ = auth_client
    authenticated_user = make_user("self@example.com", password="self-password")
    other_user = make_user("other-account@example.com", password="other-password")

    response = client.post(
        "/auth/change-password",
        json={"current_password": "other-password", "new_password": "attacker-password"},
        headers=_auth(authenticated_user),
    )

    assert response.status_code == 400
    assert client.post(
        "/auth/login",
        json={"email": other_user.email, "password": "other-password"},
    ).status_code == 200


def test_failed_change_password_update_returns_safe_error(auth_client, monkeypatch):
    client, make_user, _ = auth_client
    user = make_user("change-update-failure@example.com", password="old-password")
    reset_token = security.create_password_reset_token(user.id)

    def fail_update(*_args, **_kwargs):
        raise RuntimeError("private storage details")

    monkeypatch.setattr(security, "change_stored_user_password", fail_update)
    response = client.post(
        "/auth/change-password",
        json={"current_password": "old-password", "new_password": "new-password"},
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
