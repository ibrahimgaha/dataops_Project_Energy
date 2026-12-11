"""Copy trusted dbt marts into a small read-only DuckDB file for Metabase."""

import argparse
import os
from pathlib import Path
from uuid import uuid4

import duckdb

from ingestion.config import get_data_dir, get_environment

TRUSTED_TABLES = ("fct_energy_weather_hourly", "mart_region_daily", "dim_region", "dim_date")


def publish_marts(data_dir: Path, environment: str) -> Path:
    """Publish only the four dbt Gold tables so BI cannot query Bronze directly."""
    source = data_dir / f"{environment}.duckdb"
    target_dir = data_dir / "metabase"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "energyflow_marts.duckdb"
    temporary_target = target_dir / f"energyflow_marts_{uuid4().hex}.duckdb"
    if not source.exists():
        raise FileNotFoundError(f"DuckDB warehouse does not exist: {source}")

    source_path = str(source.resolve()).replace("'", "''")
    try:
        with duckdb.connect(str(temporary_target)) as connection:
            connection.execute(f"ATTACH DATABASE '{source_path}' AS warehouse (READ_ONLY)")
            connection.execute("BEGIN TRANSACTION")
            try:
                connection.execute("CREATE SCHEMA IF NOT EXISTS analytics_marts")
                for table in TRUSTED_TABLES:
                    connection.execute(
                        f"""
                        CREATE TABLE analytics_marts.{table} AS
                        SELECT * FROM warehouse.analytics_marts.{table}
                        """
                    )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
            finally:
                connection.execute("DETACH DATABASE warehouse")
        os.replace(temporary_target, target)
    finally:
        temporary_target.unlink(missing_ok=True)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    environment = get_environment(args.env)
    output = publish_marts(get_data_dir(), environment)
    print(f"Published trusted marts to {output}")


if __name__ == "__main__":
    main()
