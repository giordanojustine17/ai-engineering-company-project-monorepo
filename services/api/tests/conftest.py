import pytest
from fastapi.testclient import TestClient

import auth_database
import database
import security
from main import app
from user_models import UserRecord


@pytest.fixture(autouse=True)
def isolate_supplier_database(tmp_path, monkeypatch):
    """Isolate app startup and assert tests leave the default store untouched."""
    default_path = database.DEFAULT_DATABASE_PATH
    existed_before = default_path.exists()
    contents_before = default_path.read_bytes() if existed_before else None
    monkeypatch.setattr(database, "DEFAULT_DATABASE_PATH",
                        tmp_path / "suppliers.json")
    yield
    existed_after = default_path.exists()
    contents_after = default_path.read_bytes() if existed_after else None
    assert (existed_after, contents_after) == (existed_before, contents_before), (
        f"Tests modified the default supplier database at {default_path}"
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
