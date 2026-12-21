from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import CheckConstraint
from sqlmodel import SQLModel, Field as SQLField


class SupplierCountry(str, Enum):
    COLOMBIA = "Colombia"
    USA = "USA"


class SupplierCurrency(str, Enum):
    COP = "COP"
    USD = "USD"


class SupplierCategory(str, Enum):
    CARNE = "carne"
    VERDURAS_Y_HORTALIZAS = "verduras_y_hortalizas"
    SALSAS_Y_CONDIMENTOS = "salsas_y_condimentos"
    BEBIDAS = "bebidas"
    PACKAGING = "packaging"
    PRODUCTOS_LIMPIEZA = "productos_limpieza"
    LACTEOS = "lacteos"
    CARBON_Y_COMBUSTIBLE = "carbon_y_combustible"


class SupplierStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class SupplierCreate(BaseModel):
    """Supplier fields supplied when creating a directory entry."""

    model_config = ConfigDict(use_enum_values=True)

    name: str
    country: SupplierCountry
    categories: list[SupplierCategory] = Field(min_length=1)
    rate_per_unit: float = Field(gt=0)
    currency: SupplierCurrency
    status: SupplierStatus
    contact_email: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def validate_currency_matches_country(self) -> "SupplierCreate":
        expected_currency = {
            SupplierCountry.COLOMBIA.value: SupplierCurrency.COP.value,
            SupplierCountry.USA.value: SupplierCurrency.USD.value,
        }[self.country]
        if self.currency != expected_currency:
            raise ValueError(
                f"{self.country} suppliers must use {expected_currency}"
            )
        return self


class Supplier(SupplierCreate):
    """Complete stored supplier record, including its audit timestamp."""

    updated_at: datetime


class SupplierResponse(Supplier):
    """Supplier fields returned by the API, including its generated ID."""

    id: int


class SupplierRateUpdate(BaseModel):
    """A new positive supplier rate."""

    rate_per_unit: float = Field(gt=0)


class SupplierStatusUpdate(BaseModel):
    """A valid supplier status change."""

    status: SupplierStatus


class Ingredient(SQLModel, table=True):
    """An ingredient stocked by Brasaland locations."""

    __tablename__ = "ingredient"
    __table_args__ = (
        CheckConstraint(
            "category IN ('meat', 'produce', 'sauce', 'beverage', "
            "'packaging', 'cleaning')",
            name="ck_ingredient_category",
        ),
        CheckConstraint(
            "country IN ('CO', 'US')",
            name="ck_ingredient_country",
        ),
        CheckConstraint(
            "unit IN ('kg', 'litre', 'unit')",
            name="ck_ingredient_unit",
        ),
    )

    id: int | None = SQLField(default=None, primary_key=True)
    name: str
    sku: str = SQLField(unique=True, index=True)
    unit: str
    category: str
    country: str


class IngredientEntry(SQLModel, table=True):
    """A supplier delivery received at a location."""

    __tablename__ = "ingrediententry"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0", name="ck_ingrediententry_quantity_positive"),
        CheckConstraint(
            "location_id BETWEEN 1 AND 14",
            name="ck_ingrediententry_location_range",
        ),
    )

    id: int | None = SQLField(default=None, primary_key=True)
    ingredient_id: int = SQLField(foreign_key="ingredient.id")
    quantity: float
    supplier_name: str
    location_id: int
    created_at: datetime = SQLField(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    user_uuid: str


class IngredientExit(SQLModel, table=True):
    """A recorded ingredient consumption or waste event."""

    __tablename__ = "ingredientexit"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0", name="ck_ingredientexit_quantity_positive"),
        CheckConstraint(
            "reason IN ('consumption', 'waste')",
            name="ck_ingredientexit_reason",
        ),
        CheckConstraint(
            "location_id BETWEEN 1 AND 14",
            name="ck_ingredientexit_location_range",
        ),
    )

    id: int | None = SQLField(default=None, primary_key=True)
    ingredient_id: int = SQLField(foreign_key="ingredient.id")
    quantity: float
    reason: str
    location_id: int
    created_at: datetime = SQLField(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    user_uuid: str
