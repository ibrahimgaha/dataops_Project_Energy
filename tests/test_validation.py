from datetime import date

import duckdb
import pytest

from ingestion import ingest_energy as energy
from ingestion import ingest_weather as weather
from ingestion.validate_data import (
    audit_source,
    contract_fields,
    custom_rules,
    ensure_quarantine,
    field_error,
    quarantine_response,
    read_contract,
    validate_batch,
)


@pytest.fixture
def energy_record():
    # Excerpt from the real RTE record inspected in Step 1.
    return {
        "code_insee_region": "44",
        "date_heure": "2026-01-11T12:00:00+01:00",
        "nature": "Données consolidées",
        "consommation": 6529,
        "thermique": 489,
        "nucleaire": 9028,
        "eolien": "275",
        "solaire": 167,
        "hydraulique": 552,
        "bioenergies": 170,
    }


@pytest.mark.parametrize("value", ["ND", float("inf"), float("nan"), True, None])
def test_numeric_contract_rejects_bad_values(value):
    assert field_error(value, {"logicalType": "number", "required": True}) is not None


def test_valid_energy_is_marked_and_missing_measurement_is_quarantined(tmp_path, energy_record):
    good = validate_batch([energy_record], "energy_history", tmp_path, "dev")
    assert good[0]["validation_error"] is None
    bad = {**energy_record, "eolien": "ND"}
    for _ in range(2):
        marked = validate_batch([bad], "energy_history", tmp_path, "dev")
        assert "eolien" in marked[0]["validation_error"]
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        assert connection.sql("SELECT count(*) FROM raw.quarantine").fetchone() == (1,)
        assert '"ND"' in connection.sql("SELECT payload FROM raw.quarantine").fetchone()[0]


def test_bad_primary_key_is_saved_before_the_batch_fails(tmp_path, energy_record):
    del energy_record["date_heure"]
    with pytest.raises(ValueError, match="invalid record identity"):
        validate_batch([energy_record], "energy_history", tmp_path, "dev")
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        assert connection.sql("SELECT count(*) FROM raw.quarantine").fetchone() == (1,)


def test_backfill_entrypoint_keeps_invalid_correction_visible(tmp_path, monkeypatch, energy_record):
    monkeypatch.setattr(energy, "download_batch", lambda *args: [energy_record.copy()])
    energy.backfill(date(2026, 1, 11), date(2026, 1, 11), tmp_path, "dev")
    energy_record["eolien"] = "ND"
    energy.backfill(date(2026, 1, 11), date(2026, 1, 11), tmp_path, "dev")
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        errors = connection.sql("SELECT validation_error FROM raw.energy_history").fetchall()
        assert len(errors) == 1 and "eolien" in errors[0][0]


def test_existing_bronze_audit_is_repeatable(tmp_path, energy_record):
    energy_record["eolien"] = "ND"
    pipeline = energy.energy_pipeline(tmp_path, "dev")
    rows = energy.prepare_rows([energy_record], date(2026, 1, 11), date(2026, 1, 12))
    energy.load_batch(pipeline, rows)
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        ensure_quarantine(connection)
        for _ in range(2):
            audit_source(connection, "energy_history", tmp_path)
        assert connection.sql("SELECT count(*) FROM raw.quarantine").fetchone() == (1,)
        assert connection.sql(
            "SELECT validation_error IS NOT NULL FROM raw.energy_history"
        ).fetchone() == (True,)


def test_contracts_declare_owner_retention_and_identity():
    for source in ("energy_history", "energy_recent", "weather_hourly"):
        contract = read_contract(source)
        assert custom_rules(contract)["source_owner"]
        assert custom_rules(contract)["retention"]
        assert any(field.get("primaryKey") for field in contract_fields(contract).values())


def test_weather_outlier_is_quarantined(tmp_path):
    row = {
        "code_insee_region": "11",
        "hour_utc": "2024-01-01T00:00:00+00:00",
        "weather_source": "era5",
        "temperature_2m": 70,
        "proxy_city": "Paris",
        "latitude": 48.8589,
        "longitude": 2.347,
        "grid_latitude": 48.75,
        "grid_longitude": 2.25,
    }
    marked = validate_batch([row], "weather_hourly", tmp_path, "dev")
    assert "temperature_2m" in marked[0]["validation_error"]


def test_malformed_weather_response_is_recorded_before_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(weather, "download_weather", lambda *args: [{"broken": "response"}])
    with pytest.raises(ValueError, match="one result per requested region"):
        weather.ingest_weather(date(2024, 1, 1), date(2024, 1, 1), "era5", tmp_path, "dev")
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        assert connection.sql("SELECT source_name FROM raw.quarantine").fetchall() == [
            ("weather_hourly",)
        ]


def test_repeated_malformed_batch_ignores_generated_metadata(tmp_path):
    for timestamp in ("2026-11-10T10:00:00Z", "2026-11-10T11:00:00Z"):
        payload = [{"bad": "row", "validated_at": timestamp}]
        quarantine_response("energy_history", payload, "Duplicate identity", tmp_path, "dev")
    with duckdb.connect(str(tmp_path / "dev.duckdb")) as connection:
        assert connection.sql("SELECT count(*) FROM raw.quarantine").fetchone() == (1,)
