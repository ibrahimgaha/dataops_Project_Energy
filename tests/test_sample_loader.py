import duckdb

from ingestion.config import get_data_dir, get_environment
from ingestion.load_sample import load_ci_sample


def test_environment_and_data_dir_override(tmp_path, monkeypatch):
    monkeypatch.setenv("ENERGYFLOW_ENV", "prod")
    monkeypatch.setenv("ENERGYFLOW_DATA_DIR", str(tmp_path))
    assert get_environment() == "prod"
    assert get_data_dir() == tmp_path


def test_load_ci_sample_populates_valid_bronze_tables(tmp_path):
    load_ci_sample(tmp_path, "dev")
    with duckdb.connect(str(tmp_path / "dev.duckdb"), read_only=True) as connection:
        assert connection.sql("SELECT count(*) FROM raw.energy_history").fetchone() == (576,)
        assert connection.sql("SELECT count(*) FROM raw.energy_recent").fetchone() == (1152,)
        assert connection.sql("SELECT count(*) FROM raw.weather_hourly").fetchone() == (1728,)
