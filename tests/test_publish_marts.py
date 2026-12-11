import duckdb
import pytest

from ingestion.publish_marts import TRUSTED_TABLES, publish_marts


def test_publisher_copies_only_gold_tables_to_separate_file(tmp_path):
    warehouse = tmp_path / "dev.duckdb"
    with duckdb.connect(str(warehouse)) as connection:
        connection.execute("CREATE SCHEMA analytics_marts")
        connection.execute("CREATE SCHEMA raw")
        connection.execute("CREATE TABLE raw.secret_source AS SELECT 'do not copy' AS value")
        for table in TRUSTED_TABLES:
            connection.execute(
                f"CREATE TABLE analytics_marts.{table} AS SELECT 1 AS example_value"
            )

    dashboard_file = publish_marts(tmp_path, "dev")
    with duckdb.connect(str(dashboard_file), read_only=True) as connection:
        tables = connection.sql(
            """
            SELECT table_schema, table_name FROM information_schema.tables
            WHERE table_schema NOT IN ('information_schema', 'main', 'temp')
            ORDER BY table_schema, table_name
            """
        ).fetchall()
        assert tables == [("analytics_marts", table) for table in sorted(TRUSTED_TABLES)]


def test_publisher_fails_when_source_warehouse_is_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="warehouse does not exist"):
        publish_marts(tmp_path, "dev")
