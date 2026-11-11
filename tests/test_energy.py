from datetime import UTC, date, datetime

import duckdb
import pytest

from ingestion.ingest_energy import energy_pipeline, load_batch, month_batches, prepare_rows


def test_month_batches_cover_partial_and_leap_months():
    assert list(month_batches(date(2024, 1, 31), date(2024, 3, 2))) == [
        (date(2024, 1, 31), date(2024, 2, 1)),
        (date(2024, 2, 1), date(2024, 3, 1)),
        (date(2024, 3, 1), date(2024, 3, 2)),
    ]


def test_repeated_local_hour_is_two_different_instants():
    day = date(2024, 10, 27)
    rows = [
        {"code_insee_region": "11", "date_heure": "2024-10-27T02:00:00+02:00"},
        {"code_insee_region": "11", "date_heure": "2024-10-27T02:00:00+01:00"},
    ]
    prepared = prepare_rows(rows, day, date(2024, 10, 28))
    assert [row["date_heure"] for row in prepared] == [
        datetime(2024, 10, 27, 0, tzinfo=UTC),
        datetime(2024, 10, 27, 1, tzinfo=UTC),
    ]


def test_duplicate_instant_rejected_even_with_different_offsets():
    rows = [
        {"code_insee_region": "11", "date_heure": "2024-10-27T02:00:00+02:00"},
        {"code_insee_region": "11", "date_heure": "2024-10-27T00:00:00+00:00"},
    ]
    with pytest.raises(ValueError, match="Duplicate RTE key"):
        prepare_rows(rows, date(2024, 10, 27), date(2024, 10, 28))


@pytest.mark.parametrize("reverse_order", [False, True])
def test_spring_clock_collision_keeps_matching_local_label(reverse_order):
    # RTE's Normandie export on 2013-03-31 gives both labels the same UTC instant.
    rows = [
        {
            "code_insee_region": "28",
            "date_heure": "2013-03-31T01:30:00+00:00",
            "heure": "02:30",
            "consommation": 4396,
        },
        {
            "code_insee_region": "28",
            "date_heure": "2013-03-31T01:30:00+00:00",
            "heure": "03:30",
            "consommation": 4305,
        },
    ]
    if reverse_order:
        rows.reverse()
    prepared = prepare_rows(rows, date(2013, 3, 31), date(2013, 4, 1))
    assert [(row["heure"], row["consommation"]) for row in prepared] == [("03:30", 4305)]


def test_dlt_resumes_pending_batch_and_rerun_keeps_one_record(tmp_path):
    # Minimal excerpt from the RTE historical response inspected in Step 1.
    record = {
        "code_insee_region": "44",
        "date_heure": "2026-01-11T12:00:00+01:00",
        "consommation": 6529,
    }
    pipeline = energy_pipeline(tmp_path, "dev")
    rows = prepare_rows([record.copy()], date(2026, 1, 11), date(2026, 1, 12))
    pipeline.extract(
        rows,
        table_name="energy_history",
        primary_key=("code_insee_region", "date_heure"),
        write_disposition="merge",
    )
    assert pipeline.has_pending_data
    pipeline = energy_pipeline(tmp_path, "dev")
    assert not pipeline.has_pending_data

    for _ in range(2):
        rows = prepare_rows([record.copy()], date(2026, 1, 11), date(2026, 1, 12))
        load_batch(pipeline, rows)

    with duckdb.connect(str(tmp_path / "dev.duckdb"), read_only=True) as connection:
        assert connection.execute(
            "SELECT code_insee_region, consommation FROM raw.energy_history"
        ).fetchall() == [("44", 6529)]


def test_recent_merge_updates_changed_measurement(tmp_path):
    # Simulate a source correction in an isolated test warehouse.
    record = {
        "code_insee_region": "32",
        "date_heure": "2026-11-09T23:00:00+00:00",
        "consommation": 6111,
    }
    pipeline = energy_pipeline(tmp_path, "dev", "recent")
    for consumption in (6111, 6112):
        record["consommation"] = consumption
        rows = prepare_rows([record.copy()], date(2026, 11, 10), date(2026, 11, 11))
        load_batch(pipeline, rows, "recent")
    with duckdb.connect(str(tmp_path / "dev.duckdb"), read_only=True) as connection:
        assert connection.sql("SELECT consommation FROM raw.energy_recent").fetchall() == [(6112,)]
