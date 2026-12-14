import logging

from fastapi.testclient import TestClient
import pytest

import database
import main
import seed
from database import get_all_suppliers, get_supplier_by_id, update_supplier
from seed import SUPPLIERS_SEED, seed_suppliers


def test_first_seed_inserts_exactly_15_suppliers(tmp_path, capsys):
    db_path = tmp_path / "suppliers.json"

    inserted_count = seed_suppliers(db_path)

    assert inserted_count == 15
    assert len(get_all_suppliers(db_path)) == 15
    assert "Inserted 15 suppliers." in capsys.readouterr().out


def test_second_seed_inserts_zero_and_keeps_15_suppliers(tmp_path):
    db_path = tmp_path / "suppliers.json"

    assert seed_suppliers(db_path) == 15
    assert seed_suppliers(db_path) == 0
    assert len(get_all_suppliers(db_path)) == 15


def test_rerunning_seed_preserves_existing_rate_and_status(tmp_path):
    db_path = tmp_path / "suppliers.json"
    seed_suppliers(db_path)

    first_seed_record = SUPPLIERS_SEED[0]
    supplier = next(
        item
        for item in get_all_suppliers(db_path)
        if item["name"] == first_seed_record["name"]
    )
    update_supplier(
        supplier["id"],
        {"rate_per_unit": 99999.0, "status": "suspended"},
        db_path,
    )

    assert seed_suppliers(db_path) == 0

    preserved_supplier = get_supplier_by_id(supplier["id"], db_path)
    assert preserved_supplier["rate_per_unit"] == 99999.0
    assert preserved_supplier["status"] == "suspended"
    assert len(get_all_suppliers(db_path)) == 15


def test_seeded_supplier_fields_match_briefing_records(tmp_path):
    db_path = tmp_path / "suppliers.json"

    seed_suppliers(db_path)
    stored_suppliers = get_all_suppliers(db_path)

    for expected in SUPPLIERS_SEED:
        matching = next(
            supplier
            for supplier in stored_suppliers
            if supplier["name"] == expected["name"]
            and supplier["country"] == expected["country"]
        )
        for field, expected_value in expected.items():
            assert matching[field] == expected_value
        assert matching["updated_at"]


@pytest.mark.parametrize("failed_operation", ["read", "write"])
def test_seed_propagates_database_failures_without_leaking_or_swallowing(
    tmp_path, monkeypatch, failed_operation, capsys
):
    private_detail = "token=hidden database=/private/path/suppliers.json"
    db_path = tmp_path / "isolated-suppliers.json"

    def fail(*_args, **_kwargs):
        raise OSError(private_detail)

    if failed_operation == "read":
        monkeypatch.setattr(seed, "seed_supplier_was_deleted", fail)
    else:
        monkeypatch.setattr(seed, "insert_supplier", fail)

    with pytest.raises(OSError, match="token=hidden"):
        seed_suppliers(db_path)

    captured = capsys.readouterr()
    assert private_detail not in captured.out
    assert private_detail not in captured.err


@pytest.mark.parametrize("failed_operation", ["read", "write"])
def test_cli_reports_sanitized_failure_and_returns_nonzero(
    tmp_path, monkeypatch, capsys, failed_operation
):
    private_detail = "token=hidden database=/private/path/suppliers.json"
    monkeypatch.setattr(
        database, "DEFAULT_DATABASE_PATH", tmp_path / "cli-failure-suppliers.json"
    )

    def fail(*_args, **_kwargs):
        raise OSError(private_detail)

    target = (
        "seed_supplier_was_deleted"
        if failed_operation == "read"
        else "insert_supplier"
    )
    monkeypatch.setattr(seed, target, fail)

    exit_code = seed.main()

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err == (
        "Seeder failed: unable to read or update the supplier database.\n"
    )
    assert private_detail not in captured.err


def test_cli_success_returns_zero_and_preserves_success_summary(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        database, "DEFAULT_DATABASE_PATH", tmp_path / "cli-suppliers.json"
    )

    exit_code = seed.main()

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    assert "Inserted 15 suppliers. Total suppliers: 15." in captured.out


def test_cli_entrypoint_uses_returned_exit_code(monkeypatch):
    exit_codes = []
    monkeypatch.setattr(seed, "main", lambda: 7)
    monkeypatch.setattr(seed.sys, "exit", exit_codes.append)

    seed.sys.exit(seed.main())

    assert exit_codes == [7]


@pytest.mark.parametrize("failed_operation", ["read", "write"])
def test_startup_aborts_with_sanitized_diagnostic_on_database_failure(
    monkeypatch, caplog, failed_operation
):
    private_detail = "token=hidden database=/private/path/suppliers.json"

    def fail(*_args, **_kwargs):
        raise OSError(private_detail)

    monkeypatch.setattr(main, "seed_suppliers", fail)
    caplog.set_level(logging.ERROR, logger="main")

    with pytest.raises(
        RuntimeError,
        match="Critical supplier database initialization failed",
    ) as error:
        with TestClient(main.app):
            pytest.fail("application startup should not complete")

    assert private_detail not in str(error.value)
    assert private_detail not in caplog.text
    assert (
        "Critical supplier database initialization failed; startup aborted"
        in caplog.text
    )
