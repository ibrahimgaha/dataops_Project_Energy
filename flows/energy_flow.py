"""Scheduled daily EnergyFlow pipeline and date-range backfill."""

import logging
import os
import subprocess
import time
from datetime import UTC, date, datetime, timedelta

import requests
from prefect import flow
from prometheus_client import start_http_server

from ingestion import update_data
from ingestion.config import PROJECT_DIR, get_data_dir, get_environment
from ingestion.metrics import PIPELINE_DURATION, PIPELINE_RUNS, update_freshness
from ingestion.publish_marts import publish_marts

LOGGER = logging.getLogger("energyflow")


def send_failure_alert(error: Exception) -> None:
    """Send a Discord webhook when configured; keep the original failure visible."""
    webhook = os.environ.get("DISCORD_WEBHOOK_URL")
    if not webhook:
        LOGGER.error("Failure alert not sent: DISCORD_WEBHOOK_URL is not configured")
        return

    response = requests.post(
        webhook,
        json={"content": f"EnergyFlow pipeline failed: {type(error).__name__}: {error}"},
        timeout=10,
    )
    response.raise_for_status()


def run_dbt_build(environment: str, data_dir) -> None:
    """Rebuild trusted marts only after the raw warehouse audit succeeds."""
    subprocess.run(
        [
            "dbt",
            "build",
            "--project-dir",
            str(PROJECT_DIR / "dbt"),
            "--profiles-dir",
            str(PROJECT_DIR / "dbt"),
            "--target",
            environment,
        ],
        check=True,
        cwd=PROJECT_DIR / "dbt",
        env={**os.environ, "ENERGYFLOW_DATA_DIR": str(data_dir)},
    )


@flow(
    name="energyflow-daily",
    retries=2,
    retry_delay_seconds=60,
    log_prints=True,
)
def energyflow_daily(
    start_date: str | None = None,
    end_date: str | None = None,
    environment: str | None = None,
) -> None:
    """Load a daily update, or backfill an inclusive date range, then run dbt."""
    started_at = time.monotonic()
    selected_environment = get_environment(environment)
    data_dir = get_data_dir()
    result = "failed"

    try:
        if (start_date is None) != (end_date is None):
            raise ValueError("Backfills require both start_date and end_date")

        coverage = update_data.energy_coverage()
        archive_end = datetime.now(UTC).date() - timedelta(days=7)
        if start_date is None:
            update_data.daily_update(
                data_dir,
                selected_environment,
                datetime.now(update_data.energy.PARIS).date(),
                coverage,
                archive_end,
            )
        else:
            first = date.fromisoformat(start_date)
            last = date.fromisoformat(end_date)
            if first > last or last >= datetime.now(update_data.energy.PARIS).date():
                raise ValueError("Backfill dates must be completed days in chronological order")
            update_data.update_range(
                first, last, data_dir, selected_environment, coverage, archive_end
            )

        run_dbt_build(selected_environment, data_dir)
        published_file = publish_marts(data_dir, selected_environment)
        update_freshness(data_dir, selected_environment)
        result = "success"
        PIPELINE_RUNS.labels(result=result).inc()
        LOGGER.info("EnergyFlow run completed; trusted dashboard file: %s", published_file)
    except Exception as error:
        PIPELINE_RUNS.labels(result=result).inc()
        try:
            send_failure_alert(error)
        except requests.RequestException:
            LOGGER.exception("Discord alert failed; preserving the pipeline failure")
        raise
    finally:
        PIPELINE_DURATION.observe(time.monotonic() - started_at)


def serve_daily_flow() -> None:
    """Serve the flow and register its daily schedule with the Prefect API."""
    start_http_server(8000)
    energyflow_daily.serve(
        name="energyflow-daily",
        cron=os.environ.get("ENERGYFLOW_CRON", "0 2 * * *"),
        timezone="Africa/Tunis",
    )


if __name__ == "__main__":
    serve_daily_flow()
