import pytest
from resend.exceptions import ResendError

import email_service


def test_sends_plain_text_password_recovery_email(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "test-resend-key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "Brasaland <no-reply@example.com>")
    captured = {}

    def fake_send(params):
        captured["params"] = params
        return {"id": "email-test-id"}

    monkeypatch.setattr(email_service.resend.Emails, "send", fake_send)

    email_service.send_password_recovery_email(
        "customer@example.com",
        "https://example.com/reset?token=private-reset-token",
    )

    assert email_service.resend.api_key == "test-resend-key"
    assert captured["params"]["from"] == "Brasaland <no-reply@example.com>"
    assert captured["params"]["to"] == ["customer@example.com"]
    assert captured["params"]["subject"] == "Reset your Brasaland password"
    assert "text" in captured["params"]
    assert "html" not in captured["params"]
    assert "https://example.com/reset?token=private-reset-token" in captured["params"]["text"]


@pytest.mark.parametrize(
    ("missing_variable", "configured_variable"),
    [
        ("RESEND_API_KEY", "RESEND_FROM_EMAIL"),
        ("RESEND_FROM_EMAIL", "RESEND_API_KEY"),
    ],
)
def test_requires_both_email_settings(monkeypatch, missing_variable, configured_variable):
    monkeypatch.delenv(missing_variable, raising=False)
    monkeypatch.setenv(configured_variable, "configured-test-value")

    with pytest.raises(RuntimeError, match=missing_variable):
        email_service.send_password_recovery_email(
            "customer@example.com", "https://example.com/reset?token=private-reset-token"
        )


def test_failed_resend_delivery_raises_sanitized_error(monkeypatch):
    api_key = "private-test-api-key"
    reset_link = "https://example.com/reset?token=private-reset-token"
    monkeypatch.setenv("RESEND_API_KEY", api_key)
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.com")

    def fail_send(_params):
        raise RuntimeError(f"request failed for {api_key} using {reset_link}")

    monkeypatch.setattr(email_service.resend.Emails, "send", fail_send)

    with pytest.raises(email_service.EmailDeliveryError) as exc_info:
        email_service.send_password_recovery_email("customer@example.com", reset_link)

    assert api_key not in str(exc_info.value)
    assert reset_link not in str(exc_info.value)


@pytest.mark.parametrize(
    ("status", "expected_category"),
    [(401, "authentication_rejected"), (403, "authentication_rejected"),
     (429, "rate_limited"), (500, "provider_or_transport_failure")],
)
def test_resend_errors_keep_only_safe_structured_diagnostics(
    monkeypatch, status, expected_category
):
    api_key = "private-api-key"
    reset_link = "https://example.test/reset?token=private-token"
    monkeypatch.setenv("RESEND_API_KEY", api_key)
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.test")

    def fail_send(_params):
        raise ResendError(
            code=status,
            error_type="AuthenticationError",
            message=f"private message {api_key} {reset_link}",
            suggested_action="private suggested action",
        )

    monkeypatch.setattr(email_service.resend.Emails, "send", fail_send)

    with pytest.raises(email_service.EmailDeliveryError) as exc_info:
        email_service.send_password_recovery_email("private@example.test", reset_link)

    error = exc_info.value
    assert error.category == expected_category
    assert error.status_code == status
    assert error.sdk_exception_type == "ResendError"
    assert api_key not in str(error)
    assert reset_link not in str(error)
    assert "private suggested action" not in str(error)


@pytest.mark.parametrize(
    ("message", "expected_reason"),
    [
        (
            "You can only send testing emails to your own email address: hidden@example.test",
            "testing_recipient_restriction",
        ),
        (
            "The sender domain has not been verified: private-domain.test",
            "sender_domain_unverified",
        ),
        (
            "Invalid recipient email address: hidden@example.test",
            "recipient_address_rejected",
        ),
        (
            "Unrecognized provider detail containing hidden@example.test and token=secret",
            "unclassified_validation_error",
        ),
    ],
)
def test_422_diagnostics_use_fixed_provider_reason_without_leaking_message(
    monkeypatch, message, expected_reason
):
    monkeypatch.setenv("RESEND_API_KEY", "private-api-key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.test")
    monkeypatch.setattr(
        email_service.resend.Emails,
        "send",
        lambda _params: (_ for _ in ()).throw(
            ResendError(
                code=422,
                error_type="validation_error",
                message=message,
                suggested_action="private suggested action",
            )
        ),
    )

    with pytest.raises(email_service.EmailDeliveryError) as exc_info:
        email_service.send_password_recovery_email(
            "private@example.test", "https://example.test/reset?token=secret"
        )

    error = exc_info.value
    assert error.category == "request_rejected"
    assert error.status_code == 422
    assert error.provider_error_type == "validation_error"
    assert error.provider_reason == expected_reason
    assert "hidden@example.test" not in str(error)
    assert "private-domain.test" not in str(error)
    assert "token=secret" not in str(error)
    assert "private suggested action" not in str(error)


def test_unrecognized_provider_error_type_is_not_logged_verbatim(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "private-api-key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.test")
    monkeypatch.setattr(
        email_service.resend.Emails,
        "send",
        lambda _params: (_ for _ in ()).throw(
            ResendError(
                code=422,
                error_type="private-error-name",
                message="opaque validation response",
                suggested_action="private suggested action",
            )
        ),
    )

    with pytest.raises(email_service.EmailDeliveryError) as exc_info:
        email_service.send_password_recovery_email(
            "private@example.test", "https://example.test/reset?token=secret"
        )

    assert exc_info.value.provider_error_type == "other"
    assert exc_info.value.provider_reason == "unclassified_validation_error"


def test_unexpected_resend_exception_is_not_leaked(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "private-api-key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.test")
    monkeypatch.setattr(
        email_service.resend.Emails,
        "send",
        lambda _params: (_ for _ in ()).throw(
            RuntimeError("private transport detail")
        ),
    )

    with pytest.raises(email_service.EmailDeliveryError) as exc_info:
        email_service.send_password_recovery_email(
            "private@example.test", "https://example.test/reset?token=secret"
        )

    assert "private transport detail" not in str(exc_info.value)
    assert exc_info.value.category == "delivery_failure"
    assert exc_info.value.status_code is None


def test_missing_resend_message_id_is_treated_as_delivery_failure(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "test-resend-key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "no-reply@example.com")
    monkeypatch.setattr(email_service.resend.Emails, "send", lambda _params: {})

    with pytest.raises(email_service.EmailDeliveryError, match="delivery failed"):
        email_service.send_password_recovery_email(
            "customer@example.com", "https://example.com/reset?token=private-reset-token"
        )