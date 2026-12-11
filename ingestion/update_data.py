"""Refresh new data with an overlap, or backfill an explicit French calendar date."""

import argparse
import json
import os
from datetime import UTC, date, datetime, time, timedelta

import requests

from ingestion import ingest_energy as energy
from ingestion import ingest_weather as weather


def energy_coverage():
    """Use current API coverage because recent records are eventually removed."""
    base_url = energy.RTE_EXPORT.removesuffix("/exports/json")
    with requests.Session() as session:
        history = session.get(
            base_url + "/records",
            params={"select": "max(date_heure) as last", "limit": 1},
            timeout=(10, 30),
        )
        history.raise_for_status()
        recent = session.get(
            base_url.replace("eco2mix-regional-cons-def", "eco2mix-regional-tr") + "/records",
            params={"select": "min(date_heure) as first", "limit": 1},
            timeout=(10, 30),
        )
        recent.raise_for_status()
    last_history = datetime.fromisoformat(history.json()["results"][0]["last"])
    first_recent = datetime.fromisoformat(recent.json()["results"][0]["first"])
    return last_history.astimezone(energy.PARIS).date(), first_recent.astimezone(
        energy.PARIS
    ).date()


def energy_ranges(start_date, end_date, history_end, recent_start):
    """Split dates at the publication boundary without skipping unavailable dates."""
    ranges = []
    if start_date <= history_end:
        ranges.append((start_date, min(end_date, history_end), "history"))
    if end_date > history_end:
        first = max(start_date, history_end + timedelta(days=1))
        if first < recent_start:
            raise ValueError(
                f"RTE coverage gap from {first} through {recent_start - timedelta(days=1)}"
            )
        ranges.append((first, end_date, "recent"))
    return ranges


def weather_ranges(start_date, end_date, archive_end):
    # French days start in the preceding UTC date. Fetch full UTC days so
    # the later hourly join has weather on both sides of the local day boundary.
    first = datetime.combine(start_date, time.min, energy.PARIS).astimezone(UTC).date()
    last_instant = datetime.combine(end_date + timedelta(days=1), time.min, energy.PARIS)
    last = (last_instant.astimezone(UTC) - timedelta(seconds=1)).date()
    ranges = []
    if first <= archive_end:
        ranges.append((first, min(last, archive_end), "era5"))
    if last > archive_end:
        ranges.append((max(first, archive_end + timedelta(days=1)), last, "forecast"))
    return ranges


def update_range(start_date, end_date, data_dir, environment, coverage, archive_end):
    for first, last, source in energy_ranges(start_date, end_date, *coverage):
        energy.backfill(first, last, data_dir, environment, source)
    for first, last, source in weather_ranges(start_date, end_date, archive_end):
        weather.ingest_weather(first, last, source, data_dir, environment)


def daily_start(checkpoint, end_date):
    # A checkpoint describes successful runs of this command, not the maximum
    # timestamp in a table that might contain only a few historical samples.
    first = end_date - timedelta(days=6)
    if checkpoint.exists():
        last_success = date.fromisoformat(
            json.loads(checkpoint.read_text(encoding="utf-8"))["last_successful_day"]
        )
        if last_success > end_date:
            raise ValueError("The update checkpoint is ahead of the last completed day")
        first = min(first, last_success - timedelta(days=2))
    return first


def daily_update(data_dir, environment, today, coverage, archive_end):
    end_date = today - timedelta(days=1)
    checkpoint = data_dir / f"update_state_{environment}.json"
    start_date = daily_start(checkpoint, end_date)
    update_range(start_date, end_date, data_dir, environment, coverage, archive_end)

    # Historical sources revise old observations. These bounded refreshes bring
    # new consolidations and delayed ERA5 data into their own raw tables.
    history_end = coverage[0]
    history_start = history_end - timedelta(days=31)
    if checkpoint.exists():
        previous = json.loads(checkpoint.read_text(encoding="utf-8"))
        if "last_history_day" in previous:
            previous_end = date.fromisoformat(previous["last_history_day"])
            history_start = min(history_start, previous_end - timedelta(days=31))
    energy.backfill(history_start, history_end, data_dir, environment)
    weather.ingest_weather(
        archive_end - timedelta(days=7), archive_end, "era5", data_dir, environment
    )

    # Save only after every load succeeds. A failed save leaves the old checkpoint,
    # and the next run safely merges the same dates again.
    temporary = checkpoint.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            {
                "last_successful_day": end_date.isoformat(),
                "last_history_day": history_end.isoformat(),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(checkpoint)
    print(f"Daily update complete through {end_date}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--date", type=date.fromisoformat, help="Backfill one French calendar day")
    mode.add_argument("--start-date", type=date.fromisoformat)
    parser.add_argument("--end-date", type=date.fromisoformat)
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    environment = args.env or os.getenv("ENERGYFLOW_ENV", "dev")
    if environment not in ("dev", "prod"):
        parser.error("ENERGYFLOW_ENV must be 'dev' or 'prod'")
    if args.end_date is not None and args.start_date is None:
        parser.error("--end-date requires --start-date")
    if args.start_date is not None and args.end_date is None:
        parser.error("--start-date requires --end-date")

    today = datetime.now(energy.PARIS).date()
    # Seven days leaves a buffer beyond ERA5's usual five-day publication delay.
    archive_end = datetime.now(UTC).date() - timedelta(days=7)
    start_date, end_date = args.date or args.start_date, args.date or args.end_date
    if start_date and not start_date <= end_date < today:
        parser.error("Choose completed French calendar dates with start on or before end")
    coverage = energy_coverage()
    data_dir = energy.get_data_dir()
    if start_date:
        update_range(start_date, end_date, data_dir, environment, coverage, archive_end)
    else:
        daily_update(data_dir, environment, today, coverage, archive_end)


if __name__ == "__main__":
    main()
