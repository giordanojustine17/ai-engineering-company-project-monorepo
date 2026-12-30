from urllib.parse import parse_qs, urlsplit

import pytest

import security
import routes.auth as auth_routes


def test_forgot_password_sends_reset_link_for_registered_email(auth_client, monkeypatch):
    client, make_user, _ = auth_client
    user = make_user("reset@example.com")
    captured = {}

    def capture_email(recipient, reset_link):
        captured["recipient"] = recipient
        captured["reset_link"] = reset_link

    monkeypatch.setenv(
        "PASSWORD_RESET_FRONTEND_URL", "https://accounts.example.test/"
    )
    monkeypatch.setattr(
        auth_routes, "send_password_recovery_email", capture_email)

    response = client.post(
        "/auth/forgot-password", json={"email": " RESET@EXAMPLE.COM "}
    )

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

    monkeypatch.setattr(
        auth_routes, "send_password_recovery_email", fail_delivery)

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

    monkeypatch.setattr(
        auth_routes, "send_password_recovery_email", fail_delivery)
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

    response = client.post(
        "/auth/forgot-password", json={"email": "bad-url@example.com"}
    )

    assert response.status_code == 200
    assert delivery_calls == []
    assert "stage=reset_url_construction" in caplog.text
    assert "javascript:alert(1)" not in caplog.text


def test_forgot_password_handles_malformed_reset_frontend_url_safely(
    auth_client, monkeypatch, caplog
):
    client, make_user, _ = auth_client
    make_user("malformed-url@example.com")
    monkeypatch.setenv("PASSWORD_RESET_FRONTEND_URL", "https://[invalid-host")

    response = client.post(
        "/auth/forgot-password", json={"email": "malformed-url@example.com"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "message": "If an account exists for that email, reset instructions will be sent."
    }
    assert "stage=reset_url_construction" in caplog.text
    assert "invalid-host" not in caplog.text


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
