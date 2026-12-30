"""Endpoint coverage for the protected incident management API."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

import auth_database
import database
import main
import security
from auth_test_helpers import _auth
from models import (
    Incident,
    IncidentBranch,
    IncidentCategory,
    IncidentOrigin,
    IncidentStatus,
)
from user_models import UserRecord


@pytest.fixture
def incident_client(tmp_path, monkeypatch):
    """Run incident requests against a fresh SQLite database and auth store."""
    incident_engine = create_engine(
        f"sqlite:///{tmp_path / 'incidents.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(incident_engine)

    auth_path = tmp_path / "auth.json"
    monkeypatch.setattr(auth_database, "AUTH_DATABASE_PATH", auth_path)
    monkeypatch.setenv("SECRET_KEY", "isolated-incident-test-secret")
    monkeypatch.setattr(
        security,
        "get_user_by_id",
        lambda user_id: auth_database.get_user_by_id(user_id, auth_path),
    )

    def get_test_db():
        with Session(incident_engine) as session:
            yield session

    user = auth_database.create_user(
        "incident@example.com",
        security.hash_password("incident-test-password"),
        {"name": "Incident Test", "phone": "555-0100", "address": "Test"},
        db_path=auth_path,
    )
    test_app = FastAPI()
    test_app.include_router(main.incidents_router)
    test_app.add_exception_handler(
        main.RequestValidationError,
        main.safe_request_validation_error,
    )
    test_app.dependency_overrides[database.get_db] = get_test_db

    @test_app.get("/non-incident/{item_id}")
    def non_incident_route(item_id: int):
        return {"item_id": item_id}

    with TestClient(test_app) as client:
        client.headers.update(_auth(user))
        yield client, incident_engine
    test_app.dependency_overrides.clear()
    incident_engine.dispose()


def payload(**overrides):
    return {
        "title": "Fryer temperature issue",
        "description": "The fryer is not holding temperature.",
        "category": "equipment_failure",
        "origin": "branch",
        "branch": "medellin_centro",
        **overrides,
    }


def create_incident(client, **overrides):
    response = client.post("/incidents", json=payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_create_list_get_and_summary_incidents(incident_client):
    client, _engine = incident_client
    created = create_incident(client, origin="branch",
                              branch="medellin_centro")

    assert created["status"] == "open"
    assert created["id"] > 0
    assert created["created_at"]
    assert created["updated_at"]
    assert client.get("/incidents").json()[0]["id"] == created["id"]
    assert client.get(f"/incidents/{created['id']}").json() == created

    summary = client.get("/incidents/summary").json()
    assert summary["total_incidents"] == 1
    assert summary["status_counts"] == {
        "open": 1, "in_progress": 0, "resolved": 0, "discarded": 0,
    }
    assert summary["category_counts"] == {
        "equipment_failure": 1, "supply_issue": 0, "customer_complaint": 0,
        "staff_issue": 0, "facility_issue": 0, "pos_system": 0,
        "delivery_issue": 0, "other": 0,
    }
    assert summary["origin_counts"] == {
        "customer": 0, "branch": 1, "internal": 0,
    }
    assert summary["branch_counts"]["medellin_centro"] == 1
    assert sum(summary["branch_counts"].values()) == 1


def test_empty_incident_list_and_summary_are_complete(incident_client):
    client, _engine = incident_client
    assert client.get("/incidents").json() == []

    summary_response = client.get("/incidents/summary")
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert summary["total_incidents"] == 0
    for dimension in ("status_counts", "category_counts", "origin_counts", "branch_counts"):
        assert summary[dimension]
        assert set(summary[dimension].values()) == {0}


def test_create_incident_accepts_supplied_status(incident_client):
    client, _engine = incident_client
    created = create_incident(client, status="in_progress")
    assert created["status"] == "in_progress"


def test_api_description_does_not_inherit_csv_minimum_length(incident_client):
    client, _engine = incident_client
    created = create_incident(client, title="Short", description="Brief")
    assert created["description"] == "Brief"


def test_filters_combine_and_incidents_are_newest_first(incident_client):
    client, engine = incident_client
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        older = Incident(
            **payload(), created_at=now - timedelta(days=1),
            updated_at=now - timedelta(days=1),
        )
        match = Incident(
            **payload(category=IncidentCategory.SUPPLY_ISSUE.value,
                      origin=IncidentOrigin.CUSTOMER.value,
                      branch=IncidentBranch.MIAMI_DORAL.value),
            created_at=now,
            updated_at=now,
        )
        mismatch = Incident(
            **payload(category=IncidentCategory.SUPPLY_ISSUE.value),
            created_at=now + timedelta(seconds=1),
            updated_at=now + timedelta(seconds=1),
        )
        session.add_all([older, match, mismatch])
        session.commit()
        match_id = match.id
        mismatch_id = mismatch.id

    assert [item["id"] for item in client.get("/incidents").json()] == [
        mismatch_id, match_id, 1,
    ]
    filtered = client.get(
        "/incidents",
        params={
            "status": "open",
            "category": "supply_issue",
            "origin": "customer",
            "branch": "miami_doral",
        },
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [match_id]


def test_status_transition_updates_timestamp_and_rejects_forbidden(incident_client):
    client, engine = incident_client
    created = create_incident(client)
    with Session(engine) as session:
        incident = session.get(Incident, created["id"])
        assert incident is not None
        original_timestamp = incident.updated_at

    transitioned = client.patch(
        f"/incidents/{created['id']}/status", json={"status": "in_progress"}
    )
    assert transitioned.status_code == 200
    assert transitioned.json()["status"] == "in_progress"
    with Session(engine) as session:
        incident = session.get(Incident, created["id"])
        assert incident is not None
        assert incident.updated_at > original_timestamp

    forbidden = client.patch(
        f"/incidents/{created['id']}/status", json={"status": "open"}
    )
    assert forbidden.status_code == 400
    assert "not allowed" in forbidden.json()["detail"]


def test_invalid_incident_payloads_use_readable_400(incident_client):
    client, _engine = incident_client
    blank_title = client.post("/incidents", json=payload(title="  "))
    assert blank_title.status_code == 400
    errors = blank_title.json()["detail"]
    assert any(
        error["loc"][-1] == "title"
        and "must not be empty" in error["msg"]
        for error in errors
    )

    invalid_filter = client.get("/incidents", params={"status": "unknown"})
    assert invalid_filter.status_code == 400
    assert "status" in str(invalid_filter.json()["detail"])

    invalid_update = client.patch(
        "/incidents/1/status", json={"status": "unknown"}
    )
    assert invalid_update.status_code == 400


def test_missing_incident_ids_return_404(incident_client):
    client, _engine = incident_client
    assert client.get("/incidents/999").status_code == 404
    response = client.patch("/incidents/999/status", json={"status": "open"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Incident not found"


def test_all_incident_endpoints_require_authentication(incident_client):
    client, _engine = incident_client
    client.headers.pop("Authorization")
    requests = [
        client.post("/incidents", json=payload()),
        client.get("/incidents"),
        client.get("/incidents/1"),
        client.patch("/incidents/1/status", json={"status": "in_progress"}),
        client.get("/incidents/summary"),
    ]
    assert [response.status_code for response in requests] == [401] * 5


def test_non_incident_validation_remains_422(incident_client):
    client, _engine = incident_client
    response = client.get("/non-incident/not-an-integer")
    assert response.status_code == 422
