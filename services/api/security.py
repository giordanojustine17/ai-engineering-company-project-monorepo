"""Password hashing, JWT utilities, and the reusable current-user dependency."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.hash import bcrypt

from auth_database import get_user_by_id
from user_models import UserRecord


load_dotenv(Path(__file__).resolve().parent / ".env", override=False)

ALGORITHM = "HS256"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 30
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
    if not password:
        raise ValueError("Password must not be empty")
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
        {"sub": subject, "exp": expires_at},
        secret_key,
        algorithm=ALGORITHM,
    )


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
        user_id = str(UUID(payload["sub"]))
    except (HTTPException, JWTError, KeyError, TypeError, ValueError, RuntimeError):
        raise _unauthorized() from None

    user = get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user