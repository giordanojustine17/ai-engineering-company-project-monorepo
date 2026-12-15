from datetime import datetime, timedelta, timezone

import security
from auth_test_helpers import _auth


def test_auth_me_includes_profile_and_never_hash(auth_client):
    client, make_user, _ = auth_client
    user = make_user("me@example.com")

    response = client.get("/auth/me", headers=_auth(user))

    assert response.status_code == 200
    assert response.json()["profile"]["name"] == "me@example.com Name"
    assert "hashed_password" not in response.json()


def test_auth_me_rejects_expired_access_token(auth_client):
    client, make_user, _ = auth_client
    user = make_user("expired-me@example.com")
    token = security.jwt.encode(
        {
            "sub": user.id,
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        "isolated-endpoint-test-secret",
        algorithm="HS256",
    )

    response = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
