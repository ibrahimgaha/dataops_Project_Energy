from datetime import datetime, timedelta, timezone

import pytest

from ingestion.metrics import freshness_hours


def test_freshness_is_reported_in_hours():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    source_time = now - timedelta(hours=6)
    assert freshness_hours(source_time, now) == pytest.approx(6)


def test_missing_source_timestamp_is_infinite_age():
    assert freshness_hours(None) == float("inf")


def test_future_timestamp_does_not_report_negative_age():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    assert freshness_hours(now + timedelta(hours=2), now) == 0
