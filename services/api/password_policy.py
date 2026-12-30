"""Password input policy shared by request schemas and password operations."""

MAX_PASSWORD_BYTES = 72
PASSWORD_TOO_LONG_MESSAGE = "Password must be at most 72 UTF-8 bytes."


def validate_password(password: str) -> str:
    """Require a non-empty password that fits bcrypt's byte limit."""
    if not password:
        raise ValueError("Password must not be empty")
    try:
        encoded_length = len(password.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError("Password must be valid UTF-8 text") from None
    if encoded_length > MAX_PASSWORD_BYTES:
        raise ValueError(PASSWORD_TOO_LONG_MESSAGE)
    return password