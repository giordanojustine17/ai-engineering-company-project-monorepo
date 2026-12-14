"""Authenticated endpoints for the current user's profile."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from auth_database import get_profile_by_user_id, update_profile
from security import get_current_user
from user_models import ProfileRecord, ProfileResponse, ProfileUpdate, UserRecord


router = APIRouter(prefix="/profiles", tags=["profiles"])
CurrentUser = Annotated[UserRecord, Depends(get_current_user)]


def _profile_response(profile: ProfileRecord) -> ProfileResponse:
    return ProfileResponse.model_validate(profile.model_dump())


@router.get("/me", response_model=ProfileResponse)
def get_my_profile(current_user: CurrentUser) -> ProfileResponse:
    """Return the profile linked to the authenticated account."""
    profile = get_profile_by_user_id(current_user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found",
        )
    return _profile_response(profile)


@router.put("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: CurrentUser,
) -> ProfileResponse:
    """Update only the authenticated user's editable profile attributes."""
    profile = update_profile(
        current_user.id,
        payload.model_dump(exclude_unset=True, exclude_none=True),
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found",
        )
    return _profile_response(profile)
