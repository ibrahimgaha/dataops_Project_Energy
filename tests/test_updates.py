import json
from datetime import date

import pytest

from ingestion import update_data as updates


def test_energy_backfill_splits_at_consolidation_boundary():
    assert updates.energy_ranges(
        date(2026, 8, 30), date(2026, 9, 2), date(2026, 8, 31), date(2026, 9, 1)
    ) == [
        (date(2026, 8, 30), date(2026, 8, 31), "history"),
        (date(2026, 9, 1), date(2026, 9, 2), "recent"),
    ]


def test_recent_retention_gap_is_visible():
    with pytest.raises(ValueError, match="RTE coverage gap"):
        updates.energy_ranges(
            date(2026, 9, 1), date(2026, 10, 2), date(2026, 8, 31), date(2026, 10, 1)
        )


def test_weather_range_covers_local_day_and_era5_boundary():
    assert updates.weather_ranges(date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 4)) == [
        (date(2026, 11, 4), date(2026, 11, 4), "era5"),
        (date(2026, 11, 5), date(2026, 11, 6), "forecast"),
    ]


def test_first_daily_run_loads_seven_completed_days(tmp_path):
    assert updates.daily_start(tmp_path / "state.json", date(2026, 11, 10)) == date(2026, 11, 4)


def test_daily_run_catches_up_after_outage(tmp_path):
    checkpoint = tmp_path / "state.json"
    checkpoint.write_text('{"last_successful_day": "2026-10-20"}', encoding="utf-8")
    assert updates.daily_start(checkpoint, date(2026, 11, 10)) == date(2026, 10, 18)


def test_failed_refresh_keeps_checkpoint_for_retry(tmp_path, monkeypatch):
    checkpoint = tmp_path / "update_state_dev.json"
    checkpoint.write_text('{"last_successful_day": "2026-11-09"}', encoding="utf-8")
    previous = checkpoint.read_text(encoding="utf-8")
    monkeypatch.setattr(updates, "update_range", lambda *args: None)
    monkeypatch.setattr(updates.energy, "backfill", lambda *args: None)

    def unavailable_weather(*args):
        raise RuntimeError("Weather API unavailable")

    monkeypatch.setattr(updates.weather, "ingest_weather", unavailable_weather)
    with pytest.raises(RuntimeError, match="Weather API unavailable"):
        updates.daily_update(
            tmp_path,
            "dev",
            date(2026, 11, 11),
            (date(2026, 8, 31), date(2026, 9, 1)),
            date(2026, 11, 4),
        )
    assert checkpoint.read_text(encoding="utf-8") == previous


def test_successful_refresh_advances_checkpoint_after_all_loads(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(updates, "update_range", lambda *args: calls.append("updates"))
    monkeypatch.setattr(updates.energy, "backfill", lambda *args: calls.append("history"))
    monkeypatch.setattr(updates.weather, "ingest_weather", lambda *args: calls.append("era5"))
    updates.daily_update(
        tmp_path,
        "dev",
        date(2026, 11, 11),
        (date(2026, 8, 31), date(2026, 9, 1)),
        date(2026, 11, 4),
    )
    assert calls == ["updates", "history", "era5"]
    checkpoint = json.loads((tmp_path / "update_state_dev.json").read_text(encoding="utf-8"))
    assert checkpoint == {
        "last_successful_day": "2026-11-10",
        "last_history_day": "2026-08-31",
    }


def test_daily_refresh_catches_new_consolidations_after_outage(tmp_path, monkeypatch):
    checkpoint = tmp_path / "update_state_dev.json"
    checkpoint.write_text(
        '{"last_successful_day": "2026-08-01", "last_history_day": "2026-05-31"}',
        encoding="utf-8",
    )
    calls = []
    monkeypatch.setattr(updates, "update_range", lambda *args: None)
    monkeypatch.setattr(updates.energy, "backfill", lambda *args: calls.append(args))
    monkeypatch.setattr(updates.weather, "ingest_weather", lambda *args: None)
    updates.daily_update(
        tmp_path,
        "dev",
        date(2026, 11, 11),
        (date(2026, 8, 31), date(2026, 9, 1)),
        date(2026, 11, 4),
    )
    assert calls[0][:2] == (date(2026, 4, 30), date(2026, 8, 31))
