from datetime import UTC, date, datetime, timedelta

import pytest

from ingestion.ingest_weather import BATCH_DAYS, REGION_LOCATIONS, date_batches, prepare_rows

SAMPLE_DATE = date(2024, 10, 27)


@pytest.fixture
def hourly_payloads():
    # Test the response shape with missing values. Live measurements are loaded by the CLI.
    hours = [f"{SAMPLE_DATE}T{hour:02}:00" for hour in range(24)]
    return [
        {
            "location_id": index,
            "latitude": latitude,
            "longitude": longitude,
            "utc_offset_seconds": 0,
            "hourly_units": {"temperature_2m": "°C"},
            "hourly": {"time": hours.copy(), "temperature_2m": [None] * 24},
        }
        for index, (_, latitude, longitude) in enumerate(REGION_LOCATIONS.values())
    ]


def test_date_batches_cover_dates_once():
    start = date(2024, 1, 1)
    next_batch = start + timedelta(days=BATCH_DAYS)
    assert list(date_batches(start, next_batch)) == [
        (start, next_batch - timedelta(days=1)),
        (next_batch, next_batch),
    ]


def test_normalizes_one_utc_hour_per_region_even_on_clock_change(hourly_payloads):
    rows = prepare_rows(hourly_payloads, SAMPLE_DATE, SAMPLE_DATE, "era5")
    keys = {(row["code_insee_region"], row["hour_utc"]) for row in rows}
    assert len(rows) == len(keys) == 288
    assert ("11", datetime(2024, 10, 27, 2, tzinfo=UTC)) in keys
    assert rows[0]["proxy_city"] == "Paris"
    assert rows[0]["temperature_2m"] is None


def test_rejects_duplicate_hour(hourly_payloads):
    hourly_payloads[0]["hourly"]["time"][1] = hourly_payloads[0]["hourly"]["time"][0]
    with pytest.raises(ValueError, match="Unexpected hour for Paris"):
        prepare_rows(hourly_payloads, SAMPLE_DATE, SAMPLE_DATE, "era5")


def test_rejects_mismatched_temperature_array(hourly_payloads):
    hourly_payloads[0]["hourly"]["temperature_2m"].pop()
    with pytest.raises(ValueError, match="Expected 24 hourly values"):
        prepare_rows(hourly_payloads, SAMPLE_DATE, SAMPLE_DATE, "era5")


def test_rejects_wrong_location(hourly_payloads):
    hourly_payloads[0], hourly_payloads[1] = hourly_payloads[1], hourly_payloads[0]
    with pytest.raises(ValueError, match="Unexpected Open-Meteo location ID"):
        prepare_rows(hourly_payloads, SAMPLE_DATE, SAMPLE_DATE, "era5")
