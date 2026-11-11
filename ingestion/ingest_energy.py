"""Backfill consolidated and definitive RTE electricity records into DuckDB."""

import argparse
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import dlt
import requests

from ingestion.validate_data import quarantine_response, validate_batch

RTE_EXPORT = (
    "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "eco2mix-regional-cons-def/exports/json"
)
PARIS = ZoneInfo("Europe/Paris")
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RTE_RECENT_EXPORT = RTE_EXPORT.replace("eco2mix-regional-cons-def", "eco2mix-regional-tr")


def month_batches(start_date, stop_date):
    """Keep exports small enough to retry after a broken connection."""
    while start_date < stop_date:
        next_month = (start_date.replace(day=1) + timedelta(days=32)).replace(day=1)
        batch_end = min(next_month, stop_date)
        yield start_date, batch_end
        start_date = batch_end


def download_batch(session, start_date, stop_date, source="history"):
    """Request one bounded export using French local calendar dates."""
    start = datetime.combine(start_date, time.min, PARIS).isoformat()
    stop = datetime.combine(stop_date, time.min, PARIS).isoformat()
    where = f"date_heure >= date'{start}' and date_heure < date'{stop}'"
    url = RTE_EXPORT if source == "history" else RTE_RECENT_EXPORT
    response = session.get(url, params={"where": where, "limit": -1}, timeout=(10, 120))
    response.raise_for_status()
    rows = response.json()
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"Expected RTE records for {start_date} through {stop_date} (exclusive)")
    return rows


def prepare_rows(rows, start_date, stop_date, rejected_clock_rows=None):
    """Normalize UTC keys and resolve RTE's nonexistent spring clock labels."""
    rows_by_key = {}
    discarded_rows = 0
    loaded_at = datetime.now(UTC)
    for row in rows:
        region = row["code_insee_region"]
        timestamp = datetime.fromisoformat(row["date_heure"])
        if not region or timestamp.utcoffset() is None:
            raise ValueError("Each RTE row needs a region code and a timestamp with an offset")
        if not start_date <= timestamp.astimezone(PARIS).date() < stop_date:
            raise ValueError(f"RTE timestamp outside requested date range: {timestamp}")
        timestamp_utc = timestamp.astimezone(UTC)
        key = (region, timestamp_utc)
        if key in rows_by_key:
            previous = rows_by_key[key]
            local_hour = timestamp_utc.astimezone(PARIS).strftime("%H:%M")
            # At the spring clock change, RTE may publish a nonexistent 02:xx
            # label with the same UTC instant as a real 03:xx measurement.
            current_matches = row.get("heure") == local_hour
            previous_matches = previous.get("heure") == local_hour
            if current_matches == previous_matches:
                raise ValueError(f"Duplicate RTE key in export: {key}")
            discarded_rows += 1
            if rejected_clock_rows is not None:
                rejected_clock_rows.append((row if previous_matches else previous).copy())
            if previous_matches:
                continue
        row["date_heure"] = timestamp_utc
        row["loaded_at"] = loaded_at
        rows_by_key[key] = row
    if discarded_rows:
        print(f"Discarded {discarded_rows} conflicting RTE clock labels", flush=True)
    return list(rows_by_key.values())


def energy_pipeline(data_dir, environment, source="history"):
    if source not in ("history", "recent"):
        raise ValueError("Energy source must be 'history' or 'recent'")
    data_dir.mkdir(parents=True, exist_ok=True)
    pipeline = dlt.pipeline(
        pipeline_name=f"energy_{source}_{environment}",
        pipelines_dir=str(data_dir / "dlt_pipelines"),
        destination=dlt.destinations.duckdb(str(data_dir / f"{environment}.duckdb")),
        dataset_name="raw",
    )
    if pipeline.has_pending_data:
        # dlt finishes a pending package before it accepts a new batch.
        print("Resuming a pending dlt load", flush=True)
        load_info = pipeline.run()
        if load_info is not None:
            load_info.raise_on_failed_jobs()
    return pipeline


def load_batch(pipeline, rows, source="history"):
    # A merge updates the same region and instant when a date range is loaded again.
    load_info = pipeline.run(
        rows,
        table_name=f"energy_{source}",
        primary_key=("code_insee_region", "date_heure"),
        write_disposition="merge",
        loader_file_format="jsonl",
        columns={
            "column_30" if source == "history" else "column_68": {"data_type": "text"},
            "validation_error": {"data_type": "text"},
            "validated_at": {"data_type": "timestamp"},
        },
    )
    load_info.raise_on_failed_jobs()


def backfill(start_date, end_date, data_dir, environment, source="history"):
    pipeline = energy_pipeline(data_dir, environment, source)
    with requests.Session() as session:
        for batch_start, batch_stop in month_batches(start_date, end_date + timedelta(days=1)):
            print(
                f"Downloading {source}: {batch_start} through {batch_stop} (exclusive)", flush=True
            )
            rows = download_batch(session, batch_start, batch_stop, source)
            contract_source = f"energy_{source}"
            rows = validate_batch(rows, contract_source, data_dir, environment)
            clock_rows = []
            try:
                rows = prepare_rows(rows, batch_start, batch_stop, clock_rows)
            except (KeyError, TypeError, ValueError) as error:
                quarantine_response(contract_source, rows, str(error), data_dir, environment)
                raise
            for row in clock_rows:
                quarantine_response(
                    contract_source, row, "Conflicting spring clock label", data_dir, environment
                )
            load_batch(pipeline, rows, source)
            print(f"Loaded {len(rows):,} rows", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", required=True, type=date.fromisoformat)
    parser.add_argument("--end-date", required=True, type=date.fromisoformat, help="Inclusive")
    parser.add_argument("--source", choices=["history", "recent"], default="history")
    parser.add_argument(
        "--env", choices=["dev", "prod"], default=os.getenv("ENERGYFLOW_ENV", "dev")
    )
    args = parser.parse_args()
    if args.env not in ("dev", "prod"):
        parser.error("ENERGYFLOW_ENV must be 'dev' or 'prod'")
    if args.start_date > args.end_date:
        parser.error("--start-date must be on or before --end-date")
    backfill(args.start_date, args.end_date, DATA_DIR, args.env, args.source)


if __name__ == "__main__":
    main()
