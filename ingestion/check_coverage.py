"""Print valid source counts, date ranges and duplicate primary-key counts."""

import argparse

import duckdb

from ingestion.config import get_data_dir, get_environment

SOURCE_CHECKS = {
    "energy_history": ("date", "code_insee_region, date_heure"),
    "energy_recent": ("date", "code_insee_region, date_heure"),
    "weather_hourly": (
        "hour_utc",
        "code_insee_region, hour_utc, weather_source",
    ),
}


def check_coverage(data_dir, environment):
    database = data_dir / f"{environment}.duckdb"
    if not database.exists():
        raise FileNotFoundError(f"DuckDB warehouse does not exist: {database}")

    checks = {}
    with duckdb.connect(str(database), read_only=True) as connection:
        for table, (date_column, key_columns) in SOURCE_CHECKS.items():
            summary = connection.execute(
                f"""
                SELECT
                    count(*) AS total_rows,
                    count(*) FILTER (WHERE validation_error IS NULL) AS valid_rows,
                    count(*) FILTER (WHERE validation_error IS NOT NULL) AS rejected_rows,
                    count(*) - count(DISTINCT ({key_columns})) AS duplicate_keys,
                    min(try_cast({date_column} AS DATE)) FILTER
                        (WHERE validation_error IS NULL) AS first_valid_date,
                    max(try_cast({date_column} AS DATE)) FILTER
                        (WHERE validation_error IS NULL) AS last_valid_date
                FROM raw.{table}
                """
            ).fetchone()
            checks[table] = summary
            print(
                f"{table}: total={summary[0]:,}, valid={summary[1]:,}, "
                f"rejected={summary[2]:,}, duplicate_keys={summary[3]:,}, "
                f"dates={summary[4]} to {summary[5]}"
            )

    history = checks["energy_history"]
    if history[1] < 1_000_000:
        raise ValueError(
            f"Only {history[1]:,} valid historical RTE rows; "
            "at least 1,000,000 required"
        )
    duplicates = [name for name, check in checks.items() if check[3] != 0]
    if duplicates:
        raise ValueError(f"Duplicate source keys found in: {', '.join(duplicates)}")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    check_coverage(get_data_dir(), get_environment(args.env))
    print("Coverage thresholds passed.")


if __name__ == "__main__":
    main()
