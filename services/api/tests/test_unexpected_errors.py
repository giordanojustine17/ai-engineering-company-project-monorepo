"""Regression tests for safe responses to unexpected persistence failures."""

from fastapi.testclient import TestClient
import pytest

import auth_database
import database
import routes.auth as auth_routes
import routes.profiles as profiles_route
import routes.suppliers as suppliers_route
import routes.users as users_route
import security
from main import app


PRIVATE_FAILURE = "private-password token=/secret db=/srv/private/auth.json"
SAFE_ERROR = {"detail": "An unexpected error occurred. Please try again."}


@pytest.fixture
def failure_client(tmp_path, monkeypatch):
    supplier_db_path = tmp_path / "suppliers.json"
    auth_db_path = tmp_path / "auth.json"
    monkeypatch.setattr(database, "DEFAULT_DATABASE_PATH", supplier_db_path)
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", auth_db_path)
    monkeypatch.setenv("SECRET_KEY", "isolated-unexpected-error-test-secret")
    user = auth_database.create_user(
        "error-test@example.test",
        security.hash_password("error-test-password"),
        {"name": "Error Test", "phone": "555-0100", "address": "Test"},
        role="admin",
        db_path=auth_db_path,
    )
    headers = {
        "Authorization": f"Bearer {security.create_access_token(user.id)}"}

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, headers, user


def _fail(*_args, **_kwargs):
    raise RuntimeError(PRIVATE_FAILURE)


def _assert_safe_server_error(response):
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == SAFE_ERROR
    assert PRIVATE_FAILURE not in response.text


def test_supplier_read_failure_returns_safe_json_500(failure_client, monkeypatch, caplog):
    client, headers, _ = failure_client
    monkeypatch.setattr(suppliers_route, "get_all_suppliers", _fail)

    response = client.get("/suppliers", headers=headers)

    _assert_safe_server_error(response)
    assert PRIVATE_FAILURE not in caplog.text


def test_supplier_write_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, _ = failure_client
    monkeypatch.setattr(suppliers_route, "insert_supplier", _fail)

    response = client.post(
        "/suppliers",
        headers=headers,
        json={
            "name": "Failure Supplier",
            "country": "Colombia",
            "categories": ["carne"],
            "rate_per_unit": 10,
            "currency": "COP",
            "status": "active",
            "notes": "isolated",
        },
    )

    _assert_safe_server_error(response)


def test_login_database_read_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, _, _ = failure_client
    monkeypatch.setattr(auth_routes, "get_user_by_email", _fail)

    response = client.post(
        "/auth/login",
        json={"email": "error-test@example.test",
              "password": "error-test-password"},
    )

    _assert_safe_server_error(response)


def test_forgot_password_account_lookup_failure_returns_safe_json_500(
    failure_client, monkeypatch
):
    client, _, _ = failure_client
    monkeypatch.setattr(auth_routes, "get_user_by_email", _fail)

    response = client.post(
        "/auth/forgot-password", json={"email": "error-test@example.test"}
    )

    _assert_safe_server_error(response)


def test_current_user_lookup_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, _ = failure_client
    monkeypatch.setattr(security, "get_user_by_id", _fail)

    response = client.get("/auth/me", headers=headers)

    _assert_safe_server_error(response)


def test_user_management_read_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, _ = failure_client
    monkeypatch.setattr(users_route, "list_users", _fail)

    response = client.get("/users", headers=headers)

    _assert_safe_server_error(response)


def test_user_management_write_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, user = failure_client
    monkeypatch.setattr(users_route, "update_user", _fail)

    response = client.put(
        f"/users/{user.id}",
        headers=headers,
        json={"email": "changed@example.test"},
    )

    _assert_safe_server_error(response)


def test_profile_read_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, _ = failure_client
    monkeypatch.setattr(profiles_route, "get_profile_by_user_id", _fail)

    response = client.get("/profiles/me", headers=headers)

    _assert_safe_server_error(response)


def test_profile_write_failure_returns_safe_json_500(failure_client, monkeypatch):
    client, headers, _ = failure_client
    monkeypatch.setattr(profiles_route, "update_profile", _fail)

    response = client.put(
        "/profiles/me", headers=headers, json={"name": "Changed name"}
    )

    _assert_safe_server_error(response)


def test_intentional_http_errors_keep_their_status_codes(failure_client):
    client, headers, _ = failure_client

    missing_supplier = client.get("/suppliers/999999", headers=headers)
    unauthorized = client.get("/suppliers")
    invalid_login = client.post(
        "/auth/login",
        json={"email": "error-test@example.test",
              "password": "wrong-password"},
    )

    assert missing_supplier.status_code == 404
    assert unauthorized.status_code == 401
    assert invalid_login.status_code == 401
    assert missing_supplier.headers["content-type"].startswith(
        "application/json")
