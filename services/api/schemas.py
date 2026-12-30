"""Pydantic request and response schemas for inventory endpoints."""

from datetime import datetime
from pathlib import Path
import sys
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from models import (
    IncidentBranch,
    IncidentCategory,
    IncidentOrigin,
    IncidentStatus,
)

SHARED_PATH = Path(__file__).resolve().parents[2] / "packages" / "shared"
if str(SHARED_PATH) not in sys.path:
    sys.path.insert(0, str(SHARED_PATH))

from brasaland_analysis import validate_text_length  # noqa: E402


IngredientUnit = Literal["kg", "litre", "unit"]
IngredientCategory = Literal[
    "meat",
    "produce",
    "sauce",
    "beverage",
    "packaging",
    "cleaning",
]
IngredientCountry = Literal["CO", "US"]
IngredientExitReason = Literal["consumption", "waste"]


class InventorySchema(BaseModel):
    """Common settings for inventory request and response schemas."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class IngredientCreate(InventorySchema):
    """Fields accepted when creating an ingredient."""

    name: str
    sku: str
    unit: IngredientUnit
    category: IngredientCategory
    country: IngredientCountry


class IngredientResponse(InventorySchema):
    """Ingredient details with computed stock for API responses."""

    id: int
    name: str
    sku: str
    unit: IngredientUnit
    category: IngredientCategory
    country: IngredientCountry
    current_stock: float


class IngredientEntryCreate(InventorySchema):
    """Fields accepted when recording a supplier delivery."""

    ingredient_id: int
    quantity: float = Field(gt=0)
    supplier_name: str
    location_id: int = Field(ge=1, le=14)


class IngredientEntryResponse(InventorySchema):
    """Supplier delivery details returned by the API."""

    id: int
    ingredient_id: int
    quantity: float
    supplier_name: str
    location_id: int
    created_at: datetime
    user_uuid: str


class IngredientExitCreate(InventorySchema):
    """Fields accepted when recording consumption or waste."""

    ingredient_id: int
    quantity: float = Field(gt=0)
    reason: IngredientExitReason
    location_id: int = Field(ge=1, le=14)


class IngredientExitResponse(InventorySchema):
    """Consumption or waste details returned by the API."""

    id: int
    ingredient_id: int
    quantity: float
    reason: IngredientExitReason
    location_id: int
    created_at: datetime
    user_uuid: str


class IngredientEntryWithIngredientResponse(IngredientEntryResponse):
    """A delivery response including its ingredient details."""

    ingredient: IngredientResponse


class IngredientExitWithIngredientResponse(IngredientExitResponse):
    """An exit response including its ingredient details."""

    ingredient: IngredientResponse


class InventoryOrdersResponse(InventorySchema):
    """All inbound and outbound records with related ingredient details."""

    entries: list[IngredientEntryWithIngredientResponse]
    exits: list[IngredientExitWithIngredientResponse]


class IncidentSchema(BaseModel):
    """Common validation and serialization settings for incident schemas."""

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class IncidentCreate(IncidentSchema):
    """Fields accepted when creating an incident; ID and timestamps are generated."""

    title: str
    description: str
    category: IncidentCategory
    status: IncidentStatus = IncidentStatus.OPEN
    origin: IncidentOrigin
    branch: IncidentBranch

    @field_validator("title", "description")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        """Reject required text containing only whitespace."""
        if not validate_text_length(value.strip()):
            raise ValueError("must not be empty or whitespace-only")
        return value


class IncidentResponse(IncidentSchema):
    """Complete incident record returned by the API."""

    id: int
    title: str
    description: str
    category: IncidentCategory
    status: IncidentStatus
    origin: IncidentOrigin
    branch: IncidentBranch
    created_at: datetime
    updated_at: datetime


class IncidentStatusUpdate(IncidentSchema):
    """A requested incident status, validated against the shared transition rule."""

    status: IncidentStatus


class IncidentSummaryResponse(IncidentSchema):
    """Incident totals grouped by status, category, origin, and branch."""

    total_incidents: int
    status_counts: dict[IncidentStatus, int]
    category_counts: dict[IncidentCategory, int]
    origin_counts: dict[IncidentOrigin, int]
    branch_counts: dict[IncidentBranch, int]
