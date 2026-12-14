"""User account endpoints with owner/admin authorization."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from auth_database import (
    create_user,
    delete_user,
    get_user_by_id,
    list_users,
    update_user,
    update_user_password_and_invalidate_tokens,
)
from security import get_current_user, hash_password
from user_models import (
    UserRecord,
    UserRegistration,
    UserResponse,
    UserRole,
    UserUpdateRequest,
)


router = APIRouter(prefix="/users", tags=["users"])
CurrentUser = Annotated[UserRecord, Depends(get_current_user)]


def _response(user: UserRecord) -> UserResponse:
    return UserResponse.model_validate(
        user.model_dump(include={"id", "email", "is_active", "role", "created_at"})
    )


def _require_owner_or_admin(requester: UserRecord, target_id: UUID) -> None:
    if requester.id != str(target_id) and requester.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegistration) -> UserResponse:
    """Create a standard user and linked profile; role cannot be set publicly."""
    try:
        user = create_user(
            email=payload.email,
            hashed_password=hash_password(payload.password),
            profile={
                "name": payload.name,
                "phone": payload.phone,
                "address": payload.address,
            },
        )
    except ValueError as exc:
        if "already exists" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists",
            ) from exc
        raise
    return _response(user)


@router.get("", response_model=list[UserResponse])
def get_users(current_user: CurrentUser) -> list[UserResponse]:
    """List accounts for administrators only."""
    if current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return [_response(user) for user in list_users()]


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: UUID, current_user: CurrentUser) -> UserResponse:
    _require_owner_or_admin(current_user, user_id)
    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _response(user)


@router.put("/{user_id}", response_model=UserResponse)
def put_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    current_user: CurrentUser,
) -> UserResponse:
    _require_owner_or_admin(current_user, user_id)
    if payload.password is not None and current_user.id == str(user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot change your own password through this endpoint; use POST /auth/change-password",
        )
    if payload.password is not None and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins may change another user's password",
        )
    if payload.role is not None and current_user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins may change roles")

    updates: dict[str, str] = {}
    if payload.email is not None:
        updates["email"] = payload.email
    if payload.password is not None:
        updates["hashed_password"] = hash_password(payload.password)
    if payload.role is not None:
        updates["role"] = payload.role.value if isinstance(payload.role, UserRole) else payload.role

    try:
        if payload.password is not None:
            user = update_user_password_and_invalidate_tokens(user_id, updates)
        else:
            user = update_user(user_id, updates)
    except ValueError as exc:
        if "already exists" in str(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists",
            ) from exc
        raise
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _response(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_user(user_id: UUID, current_user: CurrentUser) -> None:
    _require_owner_or_admin(current_user, user_id)
    if not delete_user(user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
