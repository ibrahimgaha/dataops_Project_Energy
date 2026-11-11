"""Load hourly Open-Meteo temperatures for the 12 RTE regions."""

import argparse
import os
from datetime import UTC, date, datetime, time, timedelta
from math import isfinite
from pathlib import Path
from time import monotonic, sleep

import dlt
import requests

from ingestion.validate_data import quarantine_response, validate_batch

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
RECENT_URL = "https://api.open-meteo.com/v1/forecast"
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
BATCH_DAYS = 84
REQUEST_INTERVAL = 9

# INSEE region code to city, latitude and longitude. Coordinates are commune
# centres from geo.api.gouv.fr. Each city is a proxy for its region.
REGION_LOCATIONS = {
    "11": ("Paris", 48.8589, 2.3470),
    "24": ("Orléans", 47.8734, 1.9122),
    "27": ("Dijon", 47.3319, 5.0322),
    "28": ("Rouen", 49.4412, 1.0912),
    "32": ("Lille", 50.6311, 3.0468),
    "44": ("Strasbourg", 48.5691, 7.7621),
    "52": ("Nantes", 47.2382, -1.5603),
    "53": ("Rennes", 48.1159, -1.6884),
    "75": ("Bordeaux", 44.8624, -0.5848),
    "76": ("Toulouse", 43.6007, 1.4328),
    "84": ("Lyon", 45.7580, 4.8351),
    "93": ("Marseille", 43.2803, 5.3806),
}


def date_batches(start_date, end_date):
    while start_date <= end_date:
        batch_end = min(start_date + timedelta(days=BATCH_DAYS - 1), end_date)
        yield start_date, batch_end
        start_date = batch_end + timedelta(days=1)


def download_weather(session, start_date, end_date, source):
    locations = list(REGION_LOCATIONS.values())
    params = {
        "latitude": ",".join(str(latitude) for _, latitude, _ in locations),
        "longitude": ",".join(str(longitude) for _, _, longitude in locations),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "timezone": "UTC",
        "hourly": "temperature_2m",
        "temperature_unit": "celsius",
    }
    url = ARCHIVE_URL if source == "era5" else RECENT_URL
    if source == "era5":
        params["models"] = "era5"
    response = session.get(url, params=params, timeout=(10, 60))
    response.raise_for_status()
    return response.json()


def location_rows(payload, region, location, start_date, end_date, source, loaded_at):
    city, latitude, longitude = location
    if payload["utc_offset_seconds"] != 0 or payload["hourly_units"]["temperature_2m"] != "°C":
        raise ValueError(f"Expected UTC hours and Celsius for {city}")

    grid_latitude = float(payload["latitude"])
    grid_longitude = float(payload["longitude"])
    # Returned coordinates describe the model grid, so small differences are normal.
    if not (abs(grid_latitude - latitude) < 0.5 and abs(grid_longitude - longitude) < 0.5):
        raise ValueError(f"Unexpected grid location for {city}")

    hours = payload["hourly"]["time"]
    temperatures = payload["hourly"]["temperature_2m"]
    expected_count = ((end_date - start_date).days + 1) * 24
    if len(hours) != expected_count or len(temperatures) != expected_count:
        raise ValueError(f"Expected {expected_count} hourly values for {city}")

    first_hour = datetime.combine(start_date, time.min, UTC)
    for index, (hour, temperature) in enumerate(zip(hours, temperatures, strict=True)):
        expected_hour = first_hour + timedelta(hours=index)
        if hour != expected_hour.strftime("%Y-%m-%dT%H:%M"):
            raise ValueError(f"Unexpected hour for {city}: {hour}")
        if temperature is not None and (
            type(temperature) not in (int, float) or not isfinite(temperature)
        ):
            raise ValueError(f"Invalid temperature for {city} at {hour}")
        yield {
            "code_insee_region": region,
            "hour_utc": expected_hour,
            "temperature_2m": temperature,
            "weather_source": source,
            "proxy_city": city,
            "latitude": latitude,
            "longitude": longitude,
            "grid_latitude": grid_latitude,
            "grid_longitude": grid_longitude,
            "loaded_at": loaded_at,
        }


def prepare_rows(payloads, start_date, end_date, source):
    if not isinstance(payloads, list) or len(payloads) != len(REGION_LOCATIONS):
        raise ValueError("Open-Meteo must return one result per requested region")
    loaded_at = datetime.now(UTC)
    rows = []
    for index, (payload, (region, location)) in enumerate(
        zip(payloads, REGION_LOCATIONS.items(), strict=True)
    ):
        if payload.get("location_id", 0) != index:
            raise ValueError(f"Unexpected Open-Meteo location ID for region {region}")
        rows.extend(
            location_rows(payload, region, location, start_date, end_date, source, loaded_at)
        )
    return rows


def weather_pipeline(data_dir, environment):
    data_dir.mkdir(parents=True, exist_ok=True)
    pipeline = dlt.pipeline(
        pipeline_name=f"weather_{environment}",
        pipelines_dir=str(data_dir / "dlt_pipelines"),
        destination=dlt.destinations.duckdb(str(data_dir / f"{environment}.duckdb")),
        dataset_name="raw",
    )
    if pipeline.has_pending_data:
        load_info = pipeline.run()
        if load_info is not None:
            load_info.raise_on_failed_jobs()
    return pipeline


def load_batch(pipeline, rows):
    # Keeping the source in the key lets ERA5 coexist with a provisional estimate.
    info = pipeline.run(
        rows,
        table_name="weather_hourly",
        primary_key=("code_insee_region", "hour_utc", "weather_source"),
        write_disposition="merge",
        loader_file_format="jsonl",
        columns={
            "temperature_2m": {"data_type": "double"},
            "validation_error": {"data_type": "text"},
            "validated_at": {"data_type": "timestamp"},
        },
    )
    info.raise_on_failed_jobs()


def ingest_weather(start_date, end_date, source, data_dir, environment):
    pipeline = weather_pipeline(data_dir, environment)
    next_request = monotonic()
    with requests.Session() as session:
        for batch_start, batch_end in date_batches(start_date, end_date):
            # Long ranges cost multiple calls per location on the free API.
            sleep(max(0, next_request - monotonic()))
            next_request = monotonic() + REQUEST_INTERVAL
            print(f"Downloading {source} from {batch_start} through {batch_end}", flush=True)
            payloads = download_weather(session, batch_start, batch_end, source)
            try:
                rows = prepare_rows(payloads, batch_start, batch_end, source)
            except (KeyError, TypeError, ValueError) as error:
                quarantine_response("weather_hourly", payloads, str(error), data_dir, environment)
                raise
            rows = validate_batch(rows, "weather_hourly", data_dir, environment)
            load_batch(pipeline, rows)
            missing = sum(row["temperature_2m"] is None for row in rows)
            print(f"Loaded {len(rows):,} rows, {missing:,} missing temperatures", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    date_mode = parser.add_mutually_exclusive_group(required=True)
    date_mode.add_argument("--start-date", type=date.fromisoformat, help="First UTC archive date")
    date_mode.add_argument("--recent-days", type=int, help="Load 1 to 7 completed UTC days")
    parser.add_argument("--end-date", type=date.fromisoformat, help="Last UTC archive date")
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    environment = args.env or os.getenv("ENERGYFLOW_ENV", "dev")
    if environment not in ("dev", "prod"):
        parser.error("ENERGYFLOW_ENV must be 'dev' or 'prod'")

    today = datetime.now(UTC).date()
    if args.recent_days is not None:
        if args.end_date or not 1 <= args.recent_days <= 7:
            parser.error("--recent-days accepts 1 to 7 days without --end-date")
        start_date = today - timedelta(days=args.recent_days)
        end_date = today - timedelta(days=1)
        source = "forecast"
    else:
        if args.end_date is None or not args.start_date <= args.end_date < today:
            parser.error("Choose an inclusive archive date range ending before today (UTC)")
        start_date, end_date, source = args.start_date, args.end_date, "era5"

    ingest_weather(start_date, end_date, source, DATA_DIR, environment)


if __name__ == "__main__":
    main()
