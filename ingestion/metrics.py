"""Prometheus counters and freshness values for EnergyFlow."""

from datetime import datetime, timezone
from pathlib import Path

import duckdb
from prometheus_client import Counter, Gauge, Histogram

ROWS_PROCESSED = Counter(
    "energyflow_rows_processed_total", "Input rows checked by the source contracts", ["source"]
)
ROWS_REJECTED = Counter(
    "energyflow_rows_rejected_total", "Rows rejected by the source contracts", ["source"]
)
PIPELINE_RUNS = Counter("energyflow_pipeline_runs_total", "Pipeline runs by outcome", ["result"])
PIPELINE_DURATION = Histogram(
    "energyflow_pipeline_duration_seconds", "Duration of EnergyFlow runs in seconds"
)
LATEST_DATA_TIMESTAMP = Gauge(
    "energyflow_data_latest_timestamp_seconds",
    "Unix timestamp of the latest valid record in each source",
    ["source"],
)


def record_validation_batch(source: str, processed_rows: int, rejected_rows: int) -> None:
    """Count source records as they pass through contract validation."""
    ROWS_PROCESSED.labels(source=source).inc(processed_rows)
    ROWS_REJECTED.labels(source=source).inc(rejected_rows)


def update_freshness(data_dir: Path, environment: str) -> None:
    """Publish the latest valid timestamp from each Bronze source table."""
    database = data_dir / f"{environment}.duckdb"
    if not database.exists():
        raise FileNotFoundError(f"DuckDB warehouse does not exist: {database}")

    queries = {
        "energy_history": """
            SELECT max(date_heure) FROM raw.energy_history
            WHERE validation_error IS NULL
        """,
        "energy_recent": """
            SELECT max(date_heure) FROM raw.energy_recent
            WHERE validation_error IS NULL
        """,
        "weather_hourly": """
            SELECT max(hour_utc) FROM raw.weather_hourly
            WHERE validation_error IS NULL
        """,
    }

    with duckdb.connect(str(database), read_only=True) as connection:
        for source, query in queries.items():
            result = connection.execute(query).fetchone()[0]
            if result is None:
                LATEST_DATA_TIMESTAMP.labels(source=source).set(0)
            else:
                if result.tzinfo is None:
                    result = result.replace(tzinfo=timezone.utc)
                LATEST_DATA_TIMESTAMP.labels(source=source).set(result.timestamp())


def freshness_hours(timestamp: datetime | None, now: datetime | None = None) -> float:
    """Return the age of a source timestamp in hours, for readable tests/logs."""
    if timestamp is None:
        return float("inf")
    now = now or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return max(0.0, (now - timestamp).total_seconds() / 3600)
