"""API tests for the protected inventory endpoints."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

import auth_database
import database
import main
import security
from auth_test_helpers import _auth
from user_models import UserRecord


@pytest.fixture
def inventory_client(tmp_path, monkeypatch):
    """Use isolated SQLite inventory and TinyDB stores for each test."""
    inventory_engine = create_engine(
        f"sqlite:///{tmp_path / 'inventory.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(inventory_engine)

    auth_path = tmp_path / "auth.json"
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", auth_path)
    monkeypatch.setenv("SECRET_KEY", "isolated-inventory-test-secret")
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, auth_path),
    )
    monkeypatch.setattr(main, "engine", inventory_engine)

    def get_test_db():
        with Session(inventory_engine) as session:
            yield session

    monkeypatch.setitem(
        main.app.dependency_overrides,
        database.get_db,
        get_test_db,
    )

    user = auth_database.create_user(
        "inventory@example.com",
        security.hash_password("inventory-test-password"),
        {"name": "Inventory Test", "phone": "555-0100", "address": "Test address"},
        db_path=auth_path,
    )
    with TestClient(main.app) as client:
        client.headers.update(_auth(user))
        yield client, user


def ingredient_payload(sku="TEST-BEEF-001"):
    return {
        "name": "Test beef",
        "sku": sku,
        "unit": "kg",
        "category": "meat",
        "country": "CO",
    }


def add_ingredient(client):
    response = client.post("/inventory/products", json=ingredient_payload())
    assert response.status_code == 201
    return response.json()


def test_all_six_inventory_endpoints(inventory_client):
    client, _user = inventory_client

    created = client.post("/inventory/products", json=ingredient_payload())
    assert created.status_code == 201
    ingredient_id = created.json()["id"]

    assert client.get("/inventory/products").status_code == 200
    assert client.get(
        f"/inventory/products/{ingredient_id}").status_code == 200

    inbound = client.post(
        "/inventory/orders/inbound",
        json={
            "ingredient_id": ingredient_id,
            "quantity": 10,
            "supplier_name": "Test supplier",
            "location_id": 1,
        },
    )
    assert inbound.status_code == 201

    outbound = client.post(
        "/inventory/orders/outbound",
        json={
            "ingredient_id": ingredient_id,
            "quantity": 2,
            "reason": "consumption",
            "location_id": 1,
        },
    )
    assert outbound.status_code == 201
    orders = client.get("/inventory/orders")
    assert orders.status_code == 200
    assert orders.json()["entries"][0]["ingredient"]["sku"] == ingredient_payload()[
        "sku"]
    assert orders.json()["exits"][0]["ingredient"]["sku"] == ingredient_payload()[
        "sku"]


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/inventory/products", None),
        ("post", "/inventory/products", ingredient_payload("AUTH-TEST-001")),
        ("get", "/inventory/products/1", None),
        (
            "post",
            "/inventory/orders/inbound",
            {"ingredient_id": 1, "quantity": 1,
                "supplier_name": "Test", "location_id": 1},
        ),
        (
            "post",
            "/inventory/orders/outbound",
            {"ingredient_id": 1, "quantity": 1,
                "reason": "waste", "location_id": 1},
        ),
        ("get", "/inventory/orders", None),
    ],
)
def test_all_inventory_endpoints_require_authentication(
    inventory_client, method, path, payload
):
    client, _user = inventory_client
    client.headers.pop("Authorization")

    request = getattr(client, method)
    response = request(
        path, json=payload) if payload is not None else request(path)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_new_ingredient_starts_with_zero_stock(inventory_client):
    client, _user = inventory_client

    response = client.post("/inventory/products", json=ingredient_payload())

    assert response.status_code == 201
    assert response.json()["current_stock"] == 0


def test_inbound_increases_global_stock_and_attributes_authenticated_user(
    inventory_client,
):
    client, user = inventory_client
    ingredient = add_ingredient(client)

    for quantity, location_id in ((10, 1), (7, 14)):
        response = client.post(
            "/inventory/orders/inbound",
            json={
                "ingredient_id": ingredient["id"],
                "quantity": quantity,
                "supplier_name": "Test supplier",
                "location_id": location_id,
            },
        )
        assert response.status_code == 201
        order = response.json()
        assert order["user_uuid"] == user.id
        assert order["ingredient"]["sku"] == ingredient["sku"]

    current = client.get(f"/inventory/products/{ingredient['id']}").json()
    assert current["current_stock"] == 17


def test_outbound_decreases_global_stock_and_includes_ingredient(
    inventory_client,
):
    client, user = inventory_client
    ingredient = add_ingredient(client)
    client.post(
        "/inventory/orders/inbound",
        json={
            "ingredient_id": ingredient["id"],
            "quantity": 10,
            "supplier_name": "Test supplier",
            "location_id": 1,
        },
    )

    response = client.post(
        "/inventory/orders/outbound",
        json={
            "ingredient_id": ingredient["id"],
            "quantity": 3,
            "reason": "consumption",
            "location_id": 14,
        },
    )

    assert response.status_code == 201
    order = response.json()
    assert order["user_uuid"] == user.id
    assert order["ingredient"]["name"] == ingredient["name"]
    assert order["ingredient"]["current_stock"] == 7
    assert client.get(
        f"/inventory/products/{ingredient['id']}").json()["current_stock"] == 7


def test_insufficient_stock_is_rejected_without_saving_order(inventory_client):
    client, _user = inventory_client
    ingredient = add_ingredient(client)
    before = client.get("/inventory/orders").json()

    response = client.post(
        "/inventory/orders/outbound",
        json={
            "ingredient_id": ingredient["id"],
            "quantity": 1,
            "reason": "waste",
            "location_id": 1,
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Insufficient stock for ingredient 'Test beef'. "
        "Available: 0.0, requested: 1.0."
    )
    after = client.get("/inventory/orders").json()
    assert after["exits"] == before["exits"]


def test_invalid_quantities_and_ingredient_ids_are_rejected(inventory_client):
    client, _user = inventory_client
    ingredient = add_ingredient(client)

    invalid_inbound = client.post(
        "/inventory/orders/inbound",
        json={
            "ingredient_id": ingredient["id"],
            "quantity": 0,
            "supplier_name": "Test supplier",
            "location_id": 1,
        },
    )
    invalid_outbound = client.post(
        "/inventory/orders/outbound",
        json={
            "ingredient_id": ingredient["id"],
            "quantity": -1,
            "reason": "consumption",
            "location_id": 1,
        },
    )
    missing_ingredient = client.post(
        "/inventory/orders/inbound",
        json={
            "ingredient_id": 99999,
            "quantity": 1,
            "supplier_name": "Test supplier",
            "location_id": 1,
        },
    )
    malformed_id = client.get("/inventory/products/not-an-id")

    assert invalid_inbound.status_code == 422
    assert invalid_outbound.status_code == 422
    assert missing_ingredient.status_code == 404
    assert malformed_id.status_code == 422


def test_duplicate_skus_are_rejected(inventory_client):
    client, _user = inventory_client
    first = client.post("/inventory/products", json=ingredient_payload())
    duplicate = client.post("/inventory/products", json=ingredient_payload())

    assert first.status_code == 201
    assert duplicate.status_code == 400
