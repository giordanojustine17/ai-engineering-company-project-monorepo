import pytest
from fastapi.testclient import TestClient
from sqlmodel import create_engine

import auth_database
import database
import main
import security
from main import app
from user_models import UserRecord


@pytest.fixture(autouse=True)
def isolate_supplier_database(tmp_path, monkeypatch):
    """Keep every API test's SQL and JSON stores local and temporary."""
    supplier_path = database.DEFAULT_DATABASE_PATH
    auth_path = auth_database.AUTH_DATABASE_PATH
    supplier_existed_before = supplier_path.exists()
    supplier_contents_before = (
        supplier_path.read_bytes() if supplier_existed_before else None
    )
    auth_existed_before = auth_path.exists()
    auth_contents_before = auth_path.read_bytes() if auth_existed_before else None
    monkeypatch.setattr(database, "DEFAULT_DATABASE_PATH",
                        tmp_path / "suppliers.json")
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH",
                        tmp_path / "auth.json")
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'api.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(main, "engine", test_engine)
    yield
    test_engine.dispose()
    assert (
        supplier_path.exists(),
        supplier_path.read_bytes() if supplier_path.exists() else None,
    ) == (supplier_existed_before, supplier_contents_before), (
        f"Tests modified the configured supplier database at {supplier_path}"
    )
    assert (
        auth_path.exists(),
        auth_path.read_bytes() if auth_path.exists() else None,
    ) == (auth_existed_before, auth_contents_before), (
        f"Tests modified the configured auth database at {auth_path}"
    )


@pytest.fixture
def auth_client(tmp_path, monkeypatch):
    db_path = tmp_path / "auth.json"
    monkeypatch.setenv("SECRET_KEY", "isolated-endpoint-test-secret")
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", db_path)
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, db_path),
    )

    def make_user(email: str, *, role: str = "user", password: str = "password-123") -> UserRecord:
        return auth_database.create_user(
            email,
            security.hash_password(password),
            {"name": f"{email} Name", "phone": "555-0100", "address": "Test address"},
            role=role,
            db_path=db_path,
        )

    with TestClient(app) as client:
        yield client, make_user, db_path
