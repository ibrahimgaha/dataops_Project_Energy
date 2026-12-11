"""Load the committed real sample fixtures into DuckDB for CI and offline checks."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from ingestion.config import PROJECT_DIR, get_data_dir, get_environment
from ingestion.ingest_energy import energy_pipeline
from ingestion.ingest_energy import load_batch as load_energy_batch
from ingestion.ingest_weather import load_batch as load_weather_batch
from ingestion.ingest_weather import weather_pipeline
from ingestion.validate_data import validate_batch

SAMPLE_DIR = PROJECT_DIR / "tests" / "fixtures" / "ci_sample"


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_ci_sample(data_dir: Path, environment: str) -> None:
    now = datetime.now(UTC)

    for source in ("history", "recent"):
        contract_source = f"energy_{source}"
        rows = _read_jsonl(SAMPLE_DIR / f"{contract_source}.jsonl")
        rows = validate_batch(rows, contract_source, data_dir, environment)
        for row in rows:
            row["date_heure"] = datetime.fromisoformat(row["date_heure"]).astimezone(UTC)
            row["loaded_at"] = now
        pipeline = energy_pipeline(data_dir, environment, source)
        load_energy_batch(pipeline, rows, source)

    weather_rows = _read_jsonl(SAMPLE_DIR / "weather_hourly.jsonl")
    weather_rows = validate_batch(weather_rows, "weather_hourly", data_dir, environment)
    for row in weather_rows:
        row["hour_utc"] = datetime.fromisoformat(row["hour_utc"]).astimezone(UTC)
        row["loaded_at"] = now
    pipeline = weather_pipeline(data_dir, environment)
    load_weather_batch(pipeline, weather_rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    environment = get_environment(args.env)
    load_ci_sample(get_data_dir(), environment)
    print(f"Loaded CI sample into {get_data_dir() / f'{environment}.duckdb'}")


if __name__ == "__main__":
    main()
