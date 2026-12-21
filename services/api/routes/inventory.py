"""Protected API endpoints for Brasaland ingredient inventory."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from database import get_db
from models import Ingredient, IngredientEntry, IngredientExit
from schemas import (
    IngredientCreate,
    IngredientEntryCreate,
    IngredientEntryWithIngredientResponse,
    IngredientExitCreate,
    IngredientExitWithIngredientResponse,
    IngredientResponse,
    InventoryOrdersResponse,
)
from security import get_current_user
from user_models import UserRecord


router = APIRouter(prefix="/inventory", tags=["inventory"])
DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[UserRecord, Depends(get_current_user)]


def _stock_by_ingredient(
    session: Session,
    ingredient_ids: list[int] | None = None,
) -> dict[int, float]:
    """Return net stock by ingredient, summed across all locations."""
    inbound_statement = select(
        IngredientEntry.ingredient_id,
        func.sum(IngredientEntry.quantity),
    ).group_by(IngredientEntry.ingredient_id)
    outbound_statement = select(
        IngredientExit.ingredient_id,
        func.sum(IngredientExit.quantity),
    ).group_by(IngredientExit.ingredient_id)

    if ingredient_ids is not None:
        inbound_statement = inbound_statement.where(
            IngredientEntry.ingredient_id.in_(ingredient_ids)
        )
        outbound_statement = outbound_statement.where(
            IngredientExit.ingredient_id.in_(ingredient_ids)
        )

    inbound = {
        ingredient_id: float(quantity)
        for ingredient_id, quantity in session.exec(inbound_statement).all()
    }
    outbound = {
        ingredient_id: float(quantity)
        for ingredient_id, quantity in session.exec(outbound_statement).all()
    }

    ingredient_ids_to_include = set(inbound) | set(outbound)
    if ingredient_ids is not None:
        ingredient_ids_to_include.update(ingredient_ids)

    return {
        ingredient_id: inbound.get(ingredient_id, 0.0)
        - outbound.get(ingredient_id, 0.0)
        for ingredient_id in ingredient_ids_to_include
    }


def _ingredient_response(
    ingredient: Ingredient,
    stock: float,
) -> IngredientResponse:
    """Build the public ingredient response with computed stock."""
    return IngredientResponse.model_validate(
        {**ingredient.model_dump(), "current_stock": stock}
    )


def _entry_response(
    entry: IngredientEntry,
    ingredient: Ingredient,
    stock: float,
) -> IngredientEntryWithIngredientResponse:
    """Build an inbound order response with its ingredient details."""
    return IngredientEntryWithIngredientResponse.model_validate(
        {
            **entry.model_dump(),
            "ingredient": _ingredient_response(ingredient, stock),
        }
    )


def _exit_response(
    exit_record: IngredientExit,
    ingredient: Ingredient,
    stock: float,
) -> IngredientExitWithIngredientResponse:
    """Build an outbound order response with its ingredient details."""
    return IngredientExitWithIngredientResponse.model_validate(
        {
            **exit_record.model_dump(),
            "ingredient": _ingredient_response(ingredient, stock),
        }
    )


@router.get("/products", response_model=list[IngredientResponse])
def list_ingredients(
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> list[IngredientResponse]:
    """List all ingredients and their computed stock across all locations."""
    ingredients = session.exec(
        select(Ingredient).order_by(Ingredient.id)).all()
    stock = _stock_by_ingredient(
        session,
        [ingredient.id for ingredient in ingredients if ingredient.id is not None],
    )
    return [
        _ingredient_response(ingredient, stock.get(ingredient.id, 0.0))
        for ingredient in ingredients
    ]


@router.post(
    "/products",
    response_model=IngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ingredient(
    ingredient_data: IngredientCreate,
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IngredientResponse:
    """Create an ingredient; its computed starting stock is zero."""
    ingredient = Ingredient.model_validate(ingredient_data)
    session.add(ingredient)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An ingredient with this SKU already exists",
        ) from None
    session.refresh(ingredient)
    return _ingredient_response(ingredient, 0.0)


@router.get("/products/{ingredient_id}", response_model=IngredientResponse)
def get_ingredient(
    ingredient_id: int,
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> IngredientResponse:
    """Return one ingredient and its computed stock."""
    ingredient = session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient not found",
        )
    stock = _stock_by_ingredient(session, [ingredient_id])
    return _ingredient_response(ingredient, stock.get(ingredient_id, 0.0))


@router.post(
    "/orders/inbound",
    response_model=IngredientEntryWithIngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_inbound_order(
    order_data: IngredientEntryCreate,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> IngredientEntryWithIngredientResponse:
    """Record an ingredient delivery attributed to the signed-in user."""
    ingredient = session.get(Ingredient, order_data.ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient not found",
        )

    entry = IngredientEntry(
        **order_data.model_dump(),
        user_uuid=current_user.id,
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    session.refresh(ingredient)
    stock = _stock_by_ingredient(session, [order_data.ingredient_id])
    return _entry_response(
        entry,
        ingredient,
        stock.get(order_data.ingredient_id, 0.0),
    )


@router.post(
    "/orders/outbound",
    response_model=IngredientExitWithIngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_outbound_order(
    order_data: IngredientExitCreate,
    session: DatabaseSession,
    current_user: CurrentUser,
) -> IngredientExitWithIngredientResponse:
    """Record consumption or waste when sufficient stock is available."""
    ingredient = session.get(Ingredient, order_data.ingredient_id)
    if ingredient is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingredient not found",
        )

    available = _stock_by_ingredient(session, [order_data.ingredient_id]).get(
        order_data.ingredient_id,
        0.0,
    )
    if order_data.quantity > available:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Insufficient stock for ingredient '{ingredient.name}'. "
                f"Available: {available}, requested: {order_data.quantity}."
            ),
        )

    exit_record = IngredientExit(
        **order_data.model_dump(),
        user_uuid=current_user.id,
    )
    session.add(exit_record)
    session.commit()
    session.refresh(exit_record)
    session.refresh(ingredient)
    stock_after_exit = available - order_data.quantity
    return _exit_response(exit_record, ingredient, stock_after_exit)


@router.get("/orders", response_model=InventoryOrdersResponse)
def list_orders(
    session: DatabaseSession,
    _current_user: CurrentUser,
) -> InventoryOrdersResponse:
    """List all entries and exits with related ingredient details."""
    inbound_rows = session.exec(
        select(IngredientEntry, Ingredient)
        .join(Ingredient, IngredientEntry.ingredient_id == Ingredient.id)
        .order_by(IngredientEntry.id)
    ).all()
    outbound_rows = session.exec(
        select(IngredientExit, Ingredient)
        .join(Ingredient, IngredientExit.ingredient_id == Ingredient.id)
        .order_by(IngredientExit.id)
    ).all()

    ingredient_ids = list(
        {
            ingredient.id
            for _, ingredient in [*inbound_rows, *outbound_rows]
            if ingredient.id is not None
        }
    )
    stock = _stock_by_ingredient(session, ingredient_ids)

    entries = [
        _entry_response(entry, ingredient, stock.get(ingredient.id, 0.0))
        for entry, ingredient in inbound_rows
    ]
    exits = [
        _exit_response(exit_record, ingredient, stock.get(ingredient.id, 0.0))
        for exit_record, ingredient in outbound_rows
    ]
    return InventoryOrdersResponse(entries=entries, exits=exits)
