"""Shared validation rules for Brasaland incident status transitions."""

from models import (
    IncidentBranch,
    IncidentCategory,
    IncidentOrigin,
    IncidentStatus,
)


ALLOWED_STATUS_TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    IncidentStatus.OPEN: frozenset(
        {IncidentStatus.IN_PROGRESS, IncidentStatus.DISCARDED}
    ),
    IncidentStatus.IN_PROGRESS: frozenset(
        {IncidentStatus.RESOLVED, IncidentStatus.DISCARDED}
    ),
    IncidentStatus.RESOLVED: frozenset(),
    IncidentStatus.DISCARDED: frozenset(),
}


def validate_incident_values(
    category: IncidentCategory | str,
    status: IncidentStatus | str,
    origin: IncidentOrigin | str,
    branch: IncidentBranch | str,
) -> None:
    """Validate categorical incident values shared by API and CSV seeding."""
    for enum_type, value, field_name in (
        (IncidentCategory, category, "category"),
        (IncidentStatus, status, "status"),
        (IncidentOrigin, origin, "origin"),
        (IncidentBranch, branch, "branch"),
    ):
        try:
            enum_type(value)
        except ValueError as error:
            raise ValueError(
                f"Invalid incident {field_name}: {value}") from error


def is_valid_status_transition(
    current_status: IncidentStatus,
    new_status: IncidentStatus,
) -> bool:
    """Return whether a status change is allowed by the company lifecycle."""
    return new_status in ALLOWED_STATUS_TRANSITIONS[current_status]


def validate_status_transition(
    current_status: IncidentStatus,
    new_status: IncidentStatus,
) -> None:
    """Raise ValueError unless the requested status transition is permitted."""
    if not is_valid_status_transition(current_status, new_status):
        raise ValueError(
            f"Status transition from '{current_status.value}' "
            f"to '{new_status.value}' is not allowed"
        )
