import auth_database
import security
from auth_test_helpers import _auth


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

    assert client.get(f"/users/{first.id}",
                      headers=_auth(first)).status_code == 200
    assert client.get(f"/users/{second.id}",
                      headers=_auth(first)).status_code == 403
    assert client.get(f"/users/{second.id}",
                      headers=_auth(admin)).status_code == 200
    assert client.get(f"/users/{second.id}").status_code == 401


def test_user_update_rejects_owner_password_change_but_preserves_profile_updates(auth_client):
    client, make_user, db_path = auth_client
    owner = make_user("owner@example.com", password="old-password")
    another = make_user("another@example.com")
    admin = make_user("admin@example.com", role="admin")

    escalation = client.put(
        f"/users/{owner.id}", json={"role": "admin"}, headers=_auth(owner)
    )
    password_update = client.put(
        f"/users/{owner.id}", json={"password": "new-password"}, headers=_auth(owner)
    )
    conflict = client.put(
        f"/users/{owner.id}", json={"email": another.email}, headers=_auth(owner)
    )
    profile_update = client.put(
        f"/users/{owner.id}",
        json={"email": "updated-owner@example.com"},
        headers=_auth(owner),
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
        "/auth/login",
        json={"email": "updated-owner@example.com", "password": "old-password"},
    ).status_code == 200
    assert client.post(
        "/auth/login",
        json={"email": "updated-owner@example.com", "password": "new-password"},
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
    admin = make_user(
        "admin-self-update@example.com", role="admin", password="old-password"
    )

    response = client.put(
        f"/users/{admin.id}",
        json={"password": "new-password"},
        headers=_auth(admin),
    )

    assert response.status_code == 403
    assert "POST /auth/change-password" in response.json()["detail"]
    stored_user = auth_database.get_user_by_id(admin.id, db_path)
    assert stored_user is not None
    assert security.verify_password(
        "old-password", stored_user.hashed_password)
    assert not security.verify_password(
        "new-password", stored_user.hashed_password)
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
    admin = make_user(
        "admin-secure-change@example.com", role="admin", password="old-password"
    )

    rejected = client.post(
        "/auth/change-password",
        json={"current_password": "wrong-password",
              "new_password": "new-password"},
        headers=_auth(admin),
    )
    assert rejected.status_code == 400
    assert client.post(
        "/auth/login", json={"email": admin.email, "password": "old-password"}
    ).status_code == 200

    accepted = client.post(
        "/auth/change-password",
        json={"current_password": "old-password",
              "new_password": "new-password"},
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
