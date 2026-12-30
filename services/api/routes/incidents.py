"""Protected API endpoints for Brasaland incident management."""

from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlmodel import Session, select

from database import get_db
from models import (
    Incident,
    IncidentBranch,
    IncidentCategory,
    IncidentOrigin,
    IncidentStatus,
)
from schemas import (
    IncidentCreate,
    IncidentResponse,
    IncidentStatusUpdate,
    IncidentSummaryResponse,
)
from security import get_current_user
from user_models import UserRecord


SHARED_PATH = Path(__file__).resolve().parents[3] / "packages" / "shared"
if str(SHARED_PATH) not in sys.path:
    sys.path.insert(0, str(SHARED_PATH))

from incident_validation import (  # noqa: E402
    validate_incident_values,
    validate_status_transition,
)


router = APIRouter(prefix="/incidents", tags=["incidents"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[UserRecord, Depends(get_current_user)]


@router.post(
    "",
    response_model=IncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_incident(
    incident_data: IncidentCreate,
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IncidentResponse:
    """Create an incident with supplied fields and server timestamps."""
    values = incident_data.model_dump()
    validate_incident_values(
        values["category"], values["status"], values["origin"], values["branch"]
    )
    incident = Incident(**values)
    session.add(incident)
    session.commit()
    session.refresh(incident)
    return IncidentResponse.model_validate(incident)


@router.get("", response_model=list[IncidentResponse])
def list_incidents(
    session: DatabaseSession,
    _current_user: CurrentUser,
    incident_status: IncidentStatus | None = Query(
        default=None, alias="status"),
    category: IncidentCategory | None = None,
    origin: IncidentOrigin | None = None,
    branch: IncidentBranch | None = None,
) -> list[IncidentResponse]:
    """List incidents newest-first, applying any supplied filters together."""
    statement = select(Incident)
    if incident_status is not None:
        statement = statement.where(Incident.status == incident_status)
    if category is not None:
        statement = statement.where(Incident.category == category)
    if origin is not None:
        statement = statement.where(Incident.origin == origin)
    if branch is not None:
        statement = statement.where(Incident.branch == branch)

    incidents = session.exec(
        statement.order_by(Incident.created_at.desc(), Incident.id.desc())
    ).all()
    return [IncidentResponse.model_validate(item) for item in incidents]


@router.get("/summary", response_model=IncidentSummaryResponse)
def incident_summary(
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IncidentSummaryResponse:
    """Return total incidents and complete count maps for all dimensions."""
    status_counts = {item: 0 for item in IncidentStatus}
    category_counts = {item: 0 for item in IncidentCategory}
    origin_counts = {item: 0 for item in IncidentOrigin}
    branch_counts = {item: 0 for item in IncidentBranch}

    for item, count in session.exec(
        select(Incident.status, func.count(
            Incident.id)).group_by(Incident.status)
    ).all():
        status_counts[item] = count
    for item, count in session.exec(
        select(Incident.category, func.count(Incident.id)).group_by(
            Incident.category
        )
    ).all():
        category_counts[item] = count
    for item, count in session.exec(
        select(Incident.origin, func.count(Incident.id)).group_by(
            Incident.origin
        )
    ).all():
        origin_counts[item] = count
    for item, count in session.exec(
        select(Incident.branch, func.count(Incident.id)).group_by(
            Incident.branch
        )
    ).all():
        branch_counts[item] = count

    return IncidentSummaryResponse(
        total_incidents=sum(status_counts.values()),
        status_counts=status_counts,
        category_counts=category_counts,
        origin_counts=origin_counts,
        branch_counts=branch_counts,
    )


@router.patch("/{incident_id}/status", response_model=IncidentResponse)
def update_incident_status(
    incident_id: int,
    status_data: IncidentStatusUpdate,
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IncidentResponse:
    """Apply a permitted lifecycle transition and update its audit timestamp."""
    incident = session.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )
    try:
        validate_status_transition(incident.status, status_data.status)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from None

    incident.status = status_data.status
    incident.updated_at = datetime.now(timezone.utc)
    session.add(incident)
    session.commit()
    session.refresh(incident)
    return IncidentResponse.model_validate(incident)


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(
    incident_id: int,
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IncidentResponse:
    """Return one incident or a not-found response."""
    incident = session.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )
    return IncidentResponse.model_validate(incident)
