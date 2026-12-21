"""Password hashing, JWT utilities, and the reusable current-user dependency."""

from datetime import datetime, timedelta, timezone
import hashlib
import os
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.hash import bcrypt

from config import load_service_environment
from password_policy import validate_password


load_service_environment()

from auth_database import (
    change_user_password as change_stored_user_password,
    complete_password_reset as complete_stored_password_reset,
    consume_password_reset_token as consume_stored_password_reset_token,
    get_password_reset_token,
    get_user_by_id,
    invalidate_password_reset_tokens as invalidate_stored_password_reset_tokens,
    store_password_reset_token,
)
from user_models import UserRecord


ALGORITHM = "HS256"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 30
DEFAULT_PASSWORD_RESET_EXPIRE_MINUTES = 30
ACCESS_TOKEN_PURPOSE = "access"
PASSWORD_RESET_TOKEN_PURPOSE = "password_reset"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _settings() -> tuple[str, int]:
    secret_key = os.getenv("SECRET_KEY", "").strip()
    if not secret_key:
        raise RuntimeError("SECRET_KEY must be set in the environment or .env file")
    raw_expiration = os.getenv(
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        str(DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    try:
        expiration = int(raw_expiration)
    except ValueError as exc:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be an integer") from exc
    if expiration < 1:
        raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be at least 1")
    return secret_key, expiration


def hash_password(password: str) -> str:
    """Return a bcrypt hash for the supplied password."""
    validate_password(password)
    return bcrypt.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Compare a password with its stored bcrypt hash."""
    try:
        return bcrypt.verify(password, hashed_password)
    except (TypeError, ValueError):
        return False


def create_access_token(user_id: str | UUID) -> str:
    """Create an HS256 JWT with the user UUID as subject and an expiry."""
    secret_key, expiration_minutes = _settings()
    subject = str(UUID(str(user_id)))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=expiration_minutes)
    return jwt.encode(
        {"sub": subject, "exp": expires_at, "purpose": ACCESS_TOKEN_PURPOSE},
        secret_key,
        algorithm=ALGORITHM,
    )


def _password_reset_settings() -> tuple[str, int]:
    secret_key = os.getenv("SECRET_KEY", "").strip()
    if not secret_key:
        raise RuntimeError("SECRET_KEY must be set in the environment or .env file")
    raw_expiration = os.getenv(
        "PASSWORD_RESET_EXPIRE_MINUTES",
        str(DEFAULT_PASSWORD_RESET_EXPIRE_MINUTES),
    )
    try:
        expiration = int(raw_expiration)
    except ValueError as exc:
        raise RuntimeError("PASSWORD_RESET_EXPIRE_MINUTES must be an integer") from exc
    if expiration < 1:
        raise RuntimeError("PASSWORD_RESET_EXPIRE_MINUTES must be at least 1")
    return secret_key, expiration


def _password_reset_token_hash(token: str) -> str:
    """Return a one-way digest suitable for locating a stored reset token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_password_reset_token(user_id: str | UUID) -> str:
    """Create a signed, one-time password-reset token and persist only its hash."""
    from uuid import uuid4

    secret_key, expiration_minutes = _password_reset_settings()
    subject = str(UUID(str(user_id)))
    user = get_user_by_id(subject)
    if user is None or not user.is_active:
        raise ValueError("An active user is required to create a password reset token")
    token_id = str(uuid4())
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=expiration_minutes)
    token = jwt.encode(
        {
            "sub": subject,
            "jti": token_id,
            "purpose": PASSWORD_RESET_TOKEN_PURPOSE,
            "iat": now,
            "exp": expires_at,
        },
        secret_key,
        algorithm=ALGORITHM,
    )
    store_password_reset_token(
        token_id,
        _password_reset_token_hash(token),
        subject,
        expires_at,
    )
    return token


def _decode_password_reset_token(token: str) -> dict[str, Any] | None:
    """Verify the JWT and match it to a live, unused database record."""
    try:
        secret_key, _ = _password_reset_settings()
        payload: dict[str, Any] = jwt.decode(
            token,
            secret_key,
            algorithms=[ALGORITHM],
            options={"require_sub": True, "require_exp": True, "require_jti": True},
        )
        if payload.get("purpose") != PASSWORD_RESET_TOKEN_PURPOSE:
            return None
        user_id = str(UUID(payload["sub"]))
        token_id = str(UUID(payload["jti"]))
        record = get_password_reset_token(token_id, _password_reset_token_hash(token))
        if (
            record is None
            or record["user_id"] != user_id
            or record["used_at"] is not None
        ):
            return None
        return payload
    except (JWTError, KeyError, TypeError, ValueError):
        return None


def validate_password_reset_token(token: str) -> str | None:
    """Return the associated user ID only when the token is valid and unused."""
    payload = _decode_password_reset_token(token)
    if payload is None:
        return None
    user_id = str(UUID(payload["sub"]))
    user = get_user_by_id(user_id)
    return user_id if user is not None and user.is_active else None


def consume_password_reset_token(token: str) -> str | None:
    """Atomically consume a valid token, returning its user ID at most once."""
    payload = _decode_password_reset_token(token)
    if payload is None:
        return None
    user_id = str(UUID(payload["sub"]))
    user = get_user_by_id(user_id)
    if user is None or not user.is_active:
        return None
    try:
        token_id = str(UUID(payload["jti"]))
        return consume_stored_password_reset_token(
            token_id,
            _password_reset_token_hash(token),
        )
    except (KeyError, TypeError, ValueError):
        return None


def reset_password_with_token(token: str, new_password: str) -> bool:
    """Validate and atomically apply a password reset exactly once."""
    payload = _decode_password_reset_token(token)
    if payload is None:
        return False
    try:
        user_id = str(UUID(payload["sub"]))
        token_id = str(UUID(payload["jti"]))
    except (KeyError, TypeError, ValueError):
        return False
    # Hash before entering the database operation: hashing errors do not consume
    # the token, and plaintext is never persisted or logged.
    new_hashed_password = hash_password(new_password)
    return complete_stored_password_reset(
        token_id,
        _password_reset_token_hash(token),
        user_id,
        new_hashed_password,
    )


def change_password(user_id: str | UUID, current_password: str, new_password: str) -> bool:
    """Verify and change an active user's password under the auth DB lock."""
    identifier = str(UUID(str(user_id)))
    new_hashed_password = hash_password(new_password)
    return change_stored_user_password(
        identifier,
        new_hashed_password,
        lambda existing_hash: verify_password(current_password, existing_hash),
    )


def invalidate_password_reset_tokens(user_id: str | UUID) -> int:
    """Invalidate every outstanding password-reset token for a user."""
    try:
        return invalidate_stored_password_reset_tokens(str(UUID(str(user_id))))
    except (TypeError, ValueError):
        return 0


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> UserRecord:
    """Validate a bearer token and resolve an active persisted user."""
    try:
        secret_key, _ = _settings()
        payload: dict[str, Any] = jwt.decode(
            token,
            secret_key,
            algorithms=[ALGORITHM],
            options={"require_sub": True, "require_exp": True},
        )
        # Tokens issued before purpose claims existed remain valid. Explicitly
        # typed non-access tokens (including password-reset tokens) are rejected.
        if payload.get("purpose", ACCESS_TOKEN_PURPOSE) != ACCESS_TOKEN_PURPOSE:
            raise _unauthorized()
        user_id = str(UUID(payload["sub"]))
    except (HTTPException, JWTError, KeyError, TypeError, ValueError, RuntimeError):
        raise _unauthorized() from None

    user = get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user