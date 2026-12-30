"""Tests for the canonical historical incident seeder script."""

import sys
from pathlib import Path

from sqlalchemy import func, select
from sqlmodel import Session, create_engine


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_PATH = REPOSITORY_ROOT / "scripts"
if str(SCRIPT_PATH) not in sys.path:
    sys.path.insert(0, str(SCRIPT_PATH))

import seed_incidents  # noqa: E402
from models import Incident  # noqa: E402


def test_seed_incidents_uses_temp_database_and_is_idempotent():
    """Seed the checked-in CSV only into an isolated in-memory database."""
    engine = create_engine("sqlite://")
    try:
        first = seed_incidents.seed_incidents(
            db_engine=engine,
            csv_path=REPOSITORY_ROOT
            / "content"
            / "contexts"
            / "incidents-file-analysis"
            / "incidents-brasaland.csv",
        )
        second = seed_incidents.seed_incidents(
            db_engine=engine,
            csv_path=REPOSITORY_ROOT
            / "content"
            / "contexts"
            / "incidents-file-analysis"
            / "incidents-brasaland.csv",
        )

        assert first == {"inserted": 96, "invalid": 4, "duplicates": 0}
        assert second == {"inserted": 0, "invalid": 4, "duplicates": 96}
        with Session(engine) as session:
            assert session.exec(select(func.count(Incident.id))).one()[0] == 96
    finally:
        engine.dispose()
