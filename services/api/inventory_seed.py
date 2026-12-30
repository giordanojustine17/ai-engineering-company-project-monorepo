"""Idempotently seed Brasaland's initial ingredient inventory."""

import sys
from datetime import datetime, timezone

from sqlmodel import Session, SQLModel, select

from auth_database import list_users
from database import engine
from models import Ingredient, IngredientEntry, IngredientExit


INGREDIENTS = (
    {
        "name": "Beef brisket",
        "sku": "BRS-BEEF-001",
        "unit": "kg",
        "category": "meat",
        "country": "CO",
    },
    {
        "name": "Pork ribs",
        "sku": "BRS-PORK-001",
        "unit": "kg",
        "category": "meat",
        "country": "US",
    },
    {
        "name": "Chimichurri sauce",
        "sku": "BRS-SAUCE-001",
        "unit": "litre",
        "category": "sauce",
        "country": "CO",
    },
    {
        "name": "House BBQ sauce",
        "sku": "BRS-SAUCE-002",
        "unit": "litre",
        "category": "sauce",
        "country": "US",
    },
    {
        "name": "Yuca (cassava)",
        "sku": "BRS-PROD-001",
        "unit": "kg",
        "category": "produce",
        "country": "CO",
    },
    {
        "name": "Takeaway box (M)",
        "sku": "BRS-PKG-001",
        "unit": "unit",
        "category": "packaging",
        "country": "CO",
    },
)

INBOUND_ORDERS = (
    ("BRS-BEEF-001", 50.0, "Carnes del Valle S.A.", 1),
    ("BRS-BEEF-001", 30.0, "Carnes del Valle S.A.", 1),
    ("BRS-PORK-001", 40.0, "MiamiMeat Co.", 8),
    ("BRS-SAUCE-001", 20.0, "Salsas Artesanales Ltda.", 2),
)

OUTBOUND_ORDERS = (
    ("BRS-BEEF-001", 25.0, "consumption", 1),
    ("BRS-BEEF-001", 2.0, "waste", 1),
    ("BRS-PORK-001", 10.0, "consumption", 8),
    ("BRS-SAUCE-001", 5.0, "consumption", 2),
)


def _find_user_uuid() -> str:
    """Return an existing TinyDB user's UUID without exposing user data."""
    users = list_users()
    active_users = [user for user in users if user.is_active]
    candidates = active_users or users
    if not candidates:
        raise ValueError("No TinyDB users are available for order attribution")
    return candidates[0].id


def _seed_entry(
    session: Session,
    ingredient_id: int,
    quantity: float,
    supplier_name: str,
    location_id: int,
    user_uuid: str,
) -> None:
    """Insert an inbound seed order only if its identifying fields are absent."""
    existing = session.exec(
        select(IngredientEntry).where(
            IngredientEntry.ingredient_id == ingredient_id,
            IngredientEntry.quantity == quantity,
            IngredientEntry.supplier_name == supplier_name,
            IngredientEntry.location_id == location_id,
        )
    ).first()
    if existing is None:
        session.add(
            IngredientEntry(
                ingredient_id=ingredient_id,
                quantity=quantity,
                supplier_name=supplier_name,
                location_id=location_id,
                created_at=datetime.now(timezone.utc),
                user_uuid=user_uuid,
            )
        )
        session.flush()


def _seed_exit(
    session: Session,
    ingredient_id: int,
    quantity: float,
    reason: str,
    location_id: int,
    user_uuid: str,
) -> None:
    """Insert an outbound seed order only if its identifying fields are absent."""
    existing = session.exec(
        select(IngredientExit).where(
            IngredientExit.ingredient_id == ingredient_id,
            IngredientExit.quantity == quantity,
            IngredientExit.reason == reason,
            IngredientExit.location_id == location_id,
        )
    ).first()
    if existing is None:
        session.add(
            IngredientExit(
                ingredient_id=ingredient_id,
                quantity=quantity,
                reason=reason,
                location_id=location_id,
                created_at=datetime.now(timezone.utc),
                user_uuid=user_uuid,
            )
        )
        session.flush()


def seed_inventory() -> None:
    """Ensure briefing seed ingredients and orders exist, then verify stock."""
    if engine is None:
        raise RuntimeError("DATABASE_URL is not configured")

    user_uuid = _find_user_uuid()
    SQLModel.metadata.create_all(engine)

    with Session(engine) as session:
        ingredients_by_sku: dict[str, Ingredient] = {}
        for ingredient_data in INGREDIENTS:
            ingredient = session.exec(
                select(Ingredient).where(
                    Ingredient.sku == ingredient_data["sku"])
            ).first()
            if ingredient is None:
                ingredient = Ingredient(**ingredient_data)
                session.add(ingredient)
                session.flush()
            elif any(
                getattr(ingredient, field) != value
                for field, value in ingredient_data.items()
            ):
                raise ValueError(
                    f"Existing ingredient {ingredient_data['sku']} differs from seed data"
                )
            ingredients_by_sku[ingredient_data["sku"]] = ingredient

        for sku, quantity, supplier_name, location_id in INBOUND_ORDERS:
            ingredient = ingredients_by_sku[sku]
            if ingredient.id is None:
                raise RuntimeError("Seed ingredient has no database ID")
            _seed_entry(
                session,
                ingredient.id,
                quantity,
                supplier_name,
                location_id,
                user_uuid,
            )

        for sku, quantity, reason, location_id in OUTBOUND_ORDERS:
            ingredient = ingredients_by_sku[sku]
            if ingredient.id is None:
                raise RuntimeError("Seed ingredient has no database ID")
            _seed_exit(
                session,
                ingredient.id,
                quantity,
                reason,
                location_id,
                user_uuid,
            )

        inbound_by_id: dict[int, float] = {}
        for ingredient_id, quantity in session.exec(
            select(IngredientEntry.ingredient_id, IngredientEntry.quantity)
        ).all():
            inbound_by_id[ingredient_id] = (
                inbound_by_id.get(ingredient_id, 0.0) + quantity
            )

        outbound_by_id: dict[int, float] = {}
        for ingredient_id, quantity in session.exec(
            select(IngredientExit.ingredient_id, IngredientExit.quantity)
        ).all():
            outbound_by_id[ingredient_id] = (
                outbound_by_id.get(ingredient_id, 0.0) + quantity
            )

        stocks = {
            ingredient.sku: inbound_by_id.get(ingredient.id, 0.0)
            - outbound_by_id.get(ingredient.id, 0.0)
            for ingredient in ingredients_by_sku.values()
            if ingredient.id is not None
        }
        if any(stock < 0 for stock in stocks.values()):
            raise ValueError("Inventory contains a negative stock balance")

        seeded_entry_count = sum(
            1
            for sku, quantity, supplier_name, location_id in INBOUND_ORDERS
            if session.exec(
                select(IngredientEntry.id).where(
                    IngredientEntry.ingredient_id == ingredients_by_sku[sku].id,
                    IngredientEntry.quantity == quantity,
                    IngredientEntry.supplier_name == supplier_name,
                    IngredientEntry.location_id == location_id,
                )
            ).first()
            is not None
        )
        seeded_exit_count = sum(
            1
            for sku, quantity, reason, location_id in OUTBOUND_ORDERS
            if session.exec(
                select(IngredientExit.id).where(
                    IngredientExit.ingredient_id == ingredients_by_sku[sku].id,
                    IngredientExit.quantity == quantity,
                    IngredientExit.reason == reason,
                    IngredientExit.location_id == location_id,
                )
            ).first()
            is not None
        )
        session.commit()

    print("Inventory seed verified.")
    print("Ingredients:")
    for ingredient_data in INGREDIENTS:
        print(f"- {ingredient_data['name']} ({ingredient_data['sku']})")
    print(f"Seed inbound orders present: {seeded_entry_count}")
    print(f"Seed outbound orders present: {seeded_exit_count}")
    print("Calculated stock:")
    for ingredient_data in INGREDIENTS:
        print(
            f"- {ingredient_data['sku']}: {stocks[ingredient_data['sku']]:g} {ingredient_data['unit']}")


def main() -> int:
    """Run the inventory seeder without printing database or credential data."""
    try:
        seed_inventory()
    except (OSError, ValueError, RuntimeError):
        print("Inventory seeder failed; check database and TinyDB configuration.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
