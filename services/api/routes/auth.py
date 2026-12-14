"""Authentication endpoints for JSON and OAuth2 form clients."""

import json
import logging
import os
from typing import Annotated, Any
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from auth_database import get_profile_by_user_id, get_user_by_email
from email_service import send_password_recovery_email
from email_service import EmailDeliveryError
from password_policy import validate_password
from security import (
    create_access_token,
    create_password_reset_token,
    change_password as change_user_password,
    get_current_user,
    reset_password_with_token,
    verify_password,
)
from user_models import (
    ProfileResponse,
    UserBase,
    UserRecord,
    UserResponse,
    UserWithProfileResponse,
)


router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        return validate_password(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ForgotPasswordRequest(UserBase):
    """Validated, normalized email address for a password-reset request."""


class ForgotPasswordResponse(BaseModel):
    message: str = "If an account exists for that email, reset instructions will be sent."


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)
    new_password: str = Field(min_length=1)

    @field_validator("new_password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        return validate_password(value)


class ResetPasswordResponse(BaseModel):
    message: str = "Password reset successfully."


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=1)

    @field_validator("current_password", "new_password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        return validate_password(value)


class ChangePasswordResponse(BaseModel):
    message: str = "Password changed successfully."


def _password_reset_frontend_url(token: str) -> str:
    """Build a reset URL from the trusted frontend base URL configuration."""
    base_url = os.getenv("PASSWORD_RESET_FRONTEND_URL", "").strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
    except ValueError:
        raise ValueError(
            "PASSWORD_RESET_FRONTEND_URL must be a trusted HTTP(S) base URL"
        ) from None
    if (
        not base_url
        or parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "PASSWORD_RESET_FRONTEND_URL must be a trusted HTTP(S) base URL")
    return f"{base_url}/reset-password?{urlencode({'token': token})}"


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _credentials(request: Request) -> tuple[str, str]:
    """Parse either JSON credentials or OAuth2 form username/password."""
    content_type = request.headers.get(
        "content-type", "").split(";", 1)[0].strip().lower()
    try:
        if content_type == "application/json":
            payload: Any = await request.json()
            credentials = LoginRequest.model_validate(payload)
            return credentials.email, credentials.password
        if content_type == "application/x-www-form-urlencoded" or content_type == "multipart/form-data":
            form = await request.form()
            email, password = str(form.get("username", "")), str(
                form.get("password", ""))
            validate_password(password)
            return email, password
    except (json.JSONDecodeError, ValidationError, ValueError):
        raise _invalid_credentials() from None
    raise HTTPException(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="Use JSON or form-encoded credentials",
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["email", "password"],
                        "properties": {
                            "email": {"type": "string", "format": "email"},
                            "password": {"type": "string", "format": "password"},
                        },
                        "additionalProperties": False,
                    }
                },
                "application/x-www-form-urlencoded": {
                    "schema": {
                        "type": "object",
                        "required": ["username", "password"],
                        "properties": {
                            "username": {
                                "type": "string",
                                "format": "email",
                                "description": "OAuth2 username field; supply the account email.",
                            },
                            "password": {"type": "string", "format": "password"},
                        },
                    }
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["username", "password"],
                        "properties": {
                            "username": {"type": "string", "format": "email"},
                            "password": {"type": "string", "format": "password"},
                        },
                    }
                },
            },
        }
    },
)
async def login(request: Request) -> TokenResponse:
    email, password = await _credentials(request)
    user = get_user_by_email(email)
    if user is None or not user.is_active or not verify_password(password, user.hashed_password):
        raise _invalid_credentials()
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(payload: ForgotPasswordRequest) -> ForgotPasswordResponse:
    """Request a reset email without disclosing whether the account exists."""
    user = get_user_by_email(payload.email)
    if user is not None and user.is_active:
        failure_stage = "token_creation"
        try:
            token = create_password_reset_token(user.id)
            failure_stage = "reset_url_construction"
            reset_link = _password_reset_frontend_url(token)
            failure_stage = "email_delivery"
            send_password_recovery_email(user.email, reset_link)
        except Exception as error:
            # Log only a fixed stage label: exception text and traceback may
            # contain addresses, provider details, tokens, or reset URLs.
            if isinstance(error, EmailDeliveryError):
                category = error.category
                status_code = error.status_code
                exception_type = error.sdk_exception_type or "EmailDeliveryError"
                provider_error_type = error.provider_error_type or "unavailable"
                provider_reason = error.provider_reason or "unavailable"
            else:
                category = (
                    "delivery_failure"
                    if failure_stage == "email_delivery"
                    else "internal_processing_failure"
                )
                status_code = None
                exception_type = "unclassified"
                provider_error_type = "unavailable"
                provider_reason = "unavailable"
            logger.warning(
                "Password-reset request processing failed "
                "(stage=%s category=%s sdk_exception=%s provider_status=%s "
                "provider_error_type=%s provider_reason=%s)",
                failure_stage,
                category,
                exception_type,
                status_code if status_code is not None else "unavailable",
                provider_error_type,
                provider_reason,
            )
    return ForgotPasswordResponse()


@router.post(
    "/reset-password",
    response_model=ResetPasswordResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["token", "new_password"],
                        "properties": {
                            "token": {"type": "string", "minLength": 1},
                            "new_password": {
                                "type": "string",
                                "minLength": 1,
                                "format": "password",
                            },
                        },
                        "additionalProperties": False,
                    }
                }
            },
        }
    },
)
async def reset_password(request: Request) -> ResetPasswordResponse:
    """Set a new password using a valid, single-use reset token."""
    content_type = request.headers.get(
        "content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Use a JSON request body.",
        )
    try:
        payload = ResetPasswordRequest.model_validate(await request.json())
    except (json.JSONDecodeError, ValidationError, ValueError):
        # Avoid FastAPI/Pydantic's default validation payload, which can echo
        # submitted token/password values in its `input` field.
        raise HTTPException(
            status_code=422,
            detail="Invalid password reset request.",
        ) from None
    try:
        completed = reset_password_with_token(
            payload.token, payload.new_password)
    except (OSError, RuntimeError, ValueError):
        # Keep expected storage/hash failures safe for direct TestClient callers;
        # unexpected exception types are handled by the application fallback.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset could not be completed. Please try again.",
        ) from None
    if not completed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )
    return ResetPasswordResponse()


@router.post(
    "/change-password",
    response_model=ChangePasswordResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["current_password", "new_password"],
                        "properties": {
                            "current_password": {
                                "type": "string",
                                "minLength": 1,
                                "format": "password",
                            },
                            "new_password": {
                                "type": "string",
                                "minLength": 1,
                                "format": "password",
                            },
                        },
                        "additionalProperties": False,
                    }
                }
            },
        }
    },
)
async def change_password(
    request: Request,
    current_user: Annotated[UserRecord, Depends(get_current_user)],
) -> ChangePasswordResponse:
    """Change the authenticated user's password after verifying their current one."""
    content_type = request.headers.get(
        "content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Use a JSON request body.",
        )
    try:
        payload = ChangePasswordRequest.model_validate(await request.json())
    except (json.JSONDecodeError, ValidationError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="Invalid password change request.",
        ) from None

    try:
        changed = change_user_password(
            current_user.id,
            payload.current_password,
            payload.new_password,
        )
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password change could not be completed. Please try again.",
        ) from None
    if not changed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    return ChangePasswordResponse()


@router.get("/me", response_model=UserWithProfileResponse)
def get_me(current_user: Annotated[UserRecord, Depends(get_current_user)]) -> UserWithProfileResponse:
    profile = get_profile_by_user_id(current_user.id)
    response_data = UserResponse.model_validate(
        current_user.model_dump(
            include={"id", "email", "is_active", "role", "created_at"}
        )
    ).model_dump()
    response_data["profile"] = ProfileResponse.model_validate(
        profile.model_dump()) if profile else None
    return UserWithProfileResponse.model_validate(response_data)
