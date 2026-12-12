"""Authentication endpoints for JSON and OAuth2 form clients."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, ValidationError

from auth_database import get_profile_by_user_id, get_user_by_email
from security import create_access_token, get_current_user, verify_password
from user_models import ProfileResponse, UserRecord, UserResponse, UserWithProfileResponse


router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect email or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _credentials(request: Request) -> tuple[str, str]:
    """Parse either JSON credentials or OAuth2 form username/password."""
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    try:
        if content_type == "application/json":
            payload: Any = await request.json()
            credentials = LoginRequest.model_validate(payload)
            return credentials.email, credentials.password
        if content_type == "application/x-www-form-urlencoded" or content_type == "multipart/form-data":
            form = await request.form()
            return str(form.get("username", "")), str(form.get("password", ""))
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


@router.get("/me", response_model=UserWithProfileResponse)
def get_me(current_user: Annotated[UserRecord, Depends(get_current_user)]) -> UserWithProfileResponse:
    profile = get_profile_by_user_id(current_user.id)
    response_data = UserResponse.model_validate(
        current_user.model_dump(
            include={"id", "email", "is_active", "role", "created_at"}
        )
    ).model_dump()
    response_data["profile"] = ProfileResponse.model_validate(profile.model_dump()) if profile else None
    return UserWithProfileResponse.model_validate(response_data)
