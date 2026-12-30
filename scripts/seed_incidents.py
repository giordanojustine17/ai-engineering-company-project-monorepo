"""Seed historical Brasaland incidents from the validated analyzer CSV."""

import csv
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

from sqlalchemy import Column, ForeignKey, Integer, String, Table, select
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
API_PATH = REPOSITORY_ROOT / "services" / "api"
if str(API_PATH) not in sys.path:
    sys.path.insert(0, str(API_PATH))
SHARED_ANALYSIS_PATH = REPOSITORY_ROOT / "packages" / "shared"
if str(SHARED_ANALYSIS_PATH) not in sys.path:
    sys.path.insert(0, str(SHARED_ANALYSIS_PATH))

CSV_PATH = (
    REPOSITORY_ROOT
    / "content"
    / "contexts"
    / "incidents-file-analysis"
    / "incidents-brasaland.csv"
)

from database import engine as default_engine  # noqa: E402
from models import (  # noqa: E402
    Incident,
    IncidentBranch,
    IncidentCategory,
    IncidentOrigin,
    IncidentStatus,
)
from brasaland_analysis import validate_date, validate_record  # noqa: E402
from incident_validation import validate_incident_values  # noqa: E402


# The Incident model intentionally remains the required nine-field model. This
# companion table durably records which source CSV identifiers were imported.
INCIDENT_SEED_IDS = Table(
    "incident_seed_ids",
    SQLModel.metadata,
    Column("source_incident_id", String, primary_key=True),
    Column("incident_id", Integer, ForeignKey(
        "incident.id"), unique=True, nullable=False),
)

CATEGORY_MAP = {
    "CUSTOMER_COMPLAINT": IncidentCategory.CUSTOMER_COMPLAINT,
    "FOOD_QUALITY": IncidentCategory.CUSTOMER_COMPLAINT,
    "EQUIPMENT": IncidentCategory.EQUIPMENT_FAILURE,
    "SUPPLY": IncidentCategory.SUPPLY_ISSUE,
    "STAFF": IncidentCategory.STAFF_ISSUE,
}
STATUS_MAP = {
    "OPEN": IncidentStatus.OPEN,
    "CLOSED": IncidentStatus.RESOLVED,
    "DISCARDED": IncidentStatus.DISCARDED,
}
BRANCH_MAP = {
    "COL-01": IncidentBranch.MEDELLIN_CENTRO,
    "COL-02": IncidentBranch.MEDELLIN_LAURELES,
    "COL-03": IncidentBranch.MEDELLIN_ENVIGADO,
    "COL-04": IncidentBranch.MEDELLIN_BELLO,
    "COL-05": IncidentBranch.MEDELLIN_ITAGUI,
    "COL-06": IncidentBranch.BOGOTA_CHAPINERO,
    "COL-07": IncidentBranch.BOGOTA_USAQUEN,
    "COL-08": IncidentBranch.CALI_GRANADA,
    "COL-09": IncidentBranch.BARRANQUILLA_NORTE,
    "COL-10": IncidentBranch.CENTRAL,
    "FLA-01": IncidentBranch.MIAMI_DORAL,
    "FLA-02": IncidentBranch.MIAMI_HIALEAH,
    "FLA-03": IncidentBranch.MIAMI_KENDALL,
    "FLA-04": IncidentBranch.ORLANDO_INTERNATIONAL,
}


def _source_identifier(row: dict[str, str], title: str, created_at: datetime) -> str:
    """Use the CSV ID, falling back to the briefing's title/date identity."""
    source_id = row.get("incident_id", "").strip()
    if source_id:
        return source_id
    return f"{title}|{created_at.isoformat()}"


def _transform_row(row: dict[str, str]) -> tuple[str, dict[str, Any]]:
    """Validate and transform one CSV row for the Incident model."""
    is_valid, errors = validate_record(row)
    if not is_valid:
        raise ValueError(", ".join(errors))

    description = row.get("description", "")
    title = description[:120].strip()
    if not title:
        raise ValueError("empty_title")

    date_value = row.get("date", "").strip()
    if not validate_date(date_value):
        raise ValueError("invalid_date")
    try:
        created_at = datetime.strptime(date_value, "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        )
    except ValueError as error:
        raise ValueError("invalid_date") from error

    raw_category = row.get("category", "").strip()
    raw_status = row.get("status", "").strip()
    if raw_category not in CATEGORY_MAP:
        raise ValueError("unmapped_category")
    if raw_status not in STATUS_MAP:
        raise ValueError("unmapped_status")

    location_id = row.get("location_id", "").strip()
    branch = BRANCH_MAP.get(location_id, IncidentBranch.CENTRAL)
    validate_incident_values(
        CATEGORY_MAP[raw_category],
        STATUS_MAP[raw_status],
        IncidentOrigin.CUSTOMER,
        branch,
    )
    source_id = _source_identifier(row, title, created_at)

    return source_id, {
        "title": title,
        "description": description,
        "category": CATEGORY_MAP[raw_category],
        "status": STATUS_MAP[raw_status],
        "origin": IncidentOrigin.CUSTOMER,
        "branch": branch,
        "created_at": created_at,
        "updated_at": created_at,
    }


def seed_incidents(
    db_engine: Engine | None = None,
    csv_path: str | Path = CSV_PATH,
) -> dict[str, int]:
    """Seed valid historical rows once and report invalid rows to the console."""
    target_engine = db_engine or default_engine
    if target_engine is None:
        raise RuntimeError("DATABASE_URL is not configured")

    # Create only the incident tables required by this seed operation. A broad
    # metadata.create_all() would also create any missing inventory tables.
    Incident.__table__.create(target_engine, checkfirst=True)
    INCIDENT_SEED_IDS.create(target_engine, checkfirst=True)
    inserted = 0
    skipped_invalid = 0
    skipped_duplicate = 0

    with open(csv_path, "r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError("Incident CSV is empty or has no header row")
        required_headers = {
            "incident_id", "date", "location_id", "category", "description",
            "status", "reporter_id",
        }
        if not required_headers.issubset(set(reader.fieldnames)):
            raise ValueError("Incident CSV is missing required headers")

        with Session(target_engine) as session:
            existing_ids = set(
                session.execute(
                    select(INCIDENT_SEED_IDS.c.source_incident_id)
                ).scalars().all()
            )
            incident_ids = set(
                session.execute(select(Incident.id)).scalars().all()
            )
            tracked_incident_ids = set(
                session.execute(
                    select(INCIDENT_SEED_IDS.c.incident_id)
                ).scalars().all()
            )
            untracked_incident_ids = incident_ids - tracked_incident_ids
            missing_incident_ids = tracked_incident_ids - incident_ids
            if untracked_incident_ids or missing_incident_ids:
                raise RuntimeError(
                    "Incident seed preflight found unexpected records; "
                    f"untracked incident IDs: {sorted(untracked_incident_ids)[:10]}, "
                    f"tracking rows without incidents: "
                    f"{sorted(missing_incident_ids)[:10]}"
                )

            for row_number, row in enumerate(reader, start=2):
                source_id = row.get(
                    "incident_id", "").strip() or f"row-{row_number}"
                try:
                    source_id, incident_fields = _transform_row(row)
                except ValueError as error:
                    skipped_invalid += 1
                    print(
                        f"Skipped CSV row {row_number} ({source_id}): {error}")
                    continue

                if source_id in existing_ids:
                    skipped_duplicate += 1
                    continue

                incident = Incident(**incident_fields)
                session.add(incident)
                session.flush()
                if incident.id is None:
                    raise RuntimeError("Inserted incident has no database ID")
                session.execute(
                    INCIDENT_SEED_IDS.insert().values(
                        source_incident_id=source_id,
                        incident_id=incident.id,
                    )
                )
                existing_ids.add(source_id)
                inserted += 1

            session.commit()

    result = {
        "inserted": inserted,
        "invalid": skipped_invalid,
        "duplicates": skipped_duplicate,
    }
    print(
        "Incident seed complete: "
        f"{inserted} inserted, {skipped_invalid} invalid skipped, "
        f"{skipped_duplicate} duplicates skipped."
    )
    return result


def main() -> int:
    """Run the incident seeder without exposing database configuration."""
    try:
        seed_incidents()
    except (OSError, ValueError, RuntimeError):
        print(
            "Incident seeder failed; check the CSV and database configuration.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
