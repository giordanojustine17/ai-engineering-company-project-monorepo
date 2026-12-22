"""Pydantic request and response schemas for inventory endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
