"""Send password recovery emails through Resend."""

import os
import re

import resend
from resend.exceptions import ResendError

from config import load_service_environment


load_service_environment()


class EmailDeliveryError(RuntimeError):
    """Raised when the recovery email cannot be delivered."""

    def __init__(
        self,
        *,
        category: str = "delivery_failure",
        status_code: int | None = None,
        sdk_exception_type: str | None = None,
        provider_error_type: str | None = None,
        provider_reason: str | None = None,
    ) -> None:
        super().__init__("Password recovery email delivery failed")
        self.category = category
        self.status_code = status_code
        self.sdk_exception_type = sdk_exception_type
        self.provider_error_type = provider_error_type
        self.provider_reason = provider_reason


def _resend_error_diagnostics(
    error: ResendError,
) -> tuple[str, int | None, str, str | None, str]:
    """Extract safe structured fields; never return provider text verbatim."""
    raw_code = getattr(error, "code", None)
    try:
        status_code = int(raw_code)
    except (TypeError, ValueError):
        status_code = None
    if status_code is not None and not 100 <= status_code <= 599:
        status_code = None

    if status_code in {401, 403}:
        category = "authentication_rejected"
    elif status_code in {400, 404, 422}:
        category = "request_rejected"
    elif status_code == 429:
        category = "rate_limited"
    elif status_code is not None and status_code >= 500:
        category = "provider_or_transport_failure"
    else:
        category = "provider_request_failed"

    # The SDK class name is a fixed identifier, not provider-supplied text.
    exception_type = type(error).__name__
    if exception_type not in {"ResendError"}:
        exception_type = "ResendError"

    # Provider error names are emitted only when they match this small set.
    raw_error_type = getattr(error, "error_type", None)
    allowed_error_types = {
        "validation_error",
        "missing_required_field",
        "missing_api_key",
        "invalid_api_key",
        "rate_limit_exceeded",
        "application_error",
        "internal_server_error",
    }
    provider_error_type = (
        raw_error_type
        if isinstance(raw_error_type, str) and raw_error_type in allowed_error_types
        else "other"
    )

    # Convert known provider wording to fixed labels. The raw message (which
    # can echo sender, recipient, content, or a reset URL) is never logged.
    message = getattr(error, "message", "")
    message = message.lower() if isinstance(message, str) else ""
    patterns = (
        (r"testing (?:emails|mode).{0,100}(?:own email|verified email)", "testing_recipient_restriction"),
        (r"(?:only|must) send.{0,100}(?:own|verified) email", "testing_recipient_restriction"),
        (r"(?:sender )?domain.{0,80}(?:not verified|not been verified|verify)", "sender_domain_unverified"),
        (r"from.{0,50}(?:invalid|verified|domain)", "sender_address_or_domain_rejected"),
        (r"(?:recipient|to address|email address).{0,80}(?:invalid|not verified|not allowed)", "recipient_address_rejected"),
        (r"(?:invalid|malformed).{0,40}(?:email|address)", "email_address_format_rejected"),
    )
    provider_reason = "unclassified_validation_error"
    if status_code == 422 or provider_error_type in {
        "validation_error",
        "missing_required_field",
    }:
        # Recipient-specific classification must take precedence over the
        # generic invalid-email label.
        ordered_patterns = (patterns[0], patterns[1], patterns[2], patterns[3], patterns[4], patterns[5])
        if re.search(
            r"(?:recipient|to address|email address).{0,80}(?:invalid|not verified|not allowed)|"
            r"(?:invalid|not verified|not allowed).{0,80}(?:recipient|to address|email address)",
            message,
        ):
            provider_reason = "recipient_address_rejected"
        for pattern, safe_reason in ordered_patterns:
            if provider_reason == "recipient_address_rejected":
                break
            if re.search(pattern, message):
                provider_reason = safe_reason
                break

    return (
        category,
        status_code,
        exception_type,
        provider_error_type,
        provider_reason,
    )


def _email_settings() -> tuple[str, str]:
    """Return the configured Resend API key and sender address."""
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    from_email = os.getenv("RESEND_FROM_EMAIL", "").strip()
    missing = []
    if not api_key:
        missing.append("RESEND_API_KEY")
    if not from_email:
        missing.append("RESEND_FROM_EMAIL")
    if missing:
        raise RuntimeError(f"Email configuration is missing: {', '.join(missing)}")
    return api_key, from_email


def send_password_recovery_email(recipient_email: str, reset_link: str) -> None:
    """Send a plain-text password recovery email to one recipient.

    Secrets and the reset link are deliberately excluded from error details.
    """
    api_key, from_email = _email_settings()
    resend.api_key = api_key

    try:
        response = resend.Emails.send(
            {
                "from": from_email,
                "to": [recipient_email],
                "subject": "Reset your Brasaland password",
                "text": (
                    "We received a request to reset your Brasaland password.\n\n"
                    "Use the following link to choose a new password:\n"
                    f"{reset_link}\n\n"
                    "If you did not request a password reset, you can ignore this email."
                ),
            }
        )
    except ResendError as error:
        # Keep structured status only; the SDK message may contain sensitive
        # request/provider details and must never be logged or returned.
        (
            category,
            status_code,
            exception_type,
            provider_error_type,
            provider_reason,
        ) = _resend_error_diagnostics(error)
        raise EmailDeliveryError(
            category=category,
            status_code=status_code,
            sdk_exception_type=exception_type,
            provider_error_type=provider_error_type,
            provider_reason=provider_reason,
        ) from None
    except Exception:
        # Do not propagate SDK/client exception text or arbitrary class details.
        raise EmailDeliveryError() from None

    if not response or not response.get("id"):
        raise EmailDeliveryError()