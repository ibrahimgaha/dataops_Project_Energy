# EnergyFlow runbook

## Start the local services

1. Start Docker Desktop.
2. In PowerShell, run `./start.ps1` from the repository folder. The script creates random local MinIO and Grafana credentials in the ignored `.env` file when they are blank, then builds and starts Compose services.
3. Open Prefect at `http://localhost:4200`, Metabase at `http://localhost:3000`, Grafana at `http://localhost:3001`, Prometheus at `http://localhost:9090`, and the object-store console at `http://localhost:9001`.

The Docker services need an already populated `data/dev.duckdb`. Docker startup does not run a full historical API backfill.

## Ingest and transform

```powershell
& .\.venv\Scripts\python.exe -m ingestion.update_data --env dev
Push-Location dbt
..\.venv\Scripts\dbt.exe build --profiles-dir . --target dev
Pop-Location
& .\.venv\Scripts\python.exe -m ingestion.publish_marts --env dev
& .\.venv\Scripts\python.exe -m ingestion.check_coverage --env dev
```

For a date backfill, pass `--start-date YYYY-MM-DD --end-date YYYY-MM-DD` to `ingestion.update_data`. The loader merges by source key, so a failed range can be rerun. Run only one writer against a given DuckDB file.

## Check health and investigate

- `docker compose ps` shows which containers are running.
- `docker compose logs --tail 100 energyflow` shows Prefect and ingestion logs.
- `docker compose logs --tail 100 prefect-server` shows Prefect API status.
- Prometheus targets are listed at `http://localhost:9090/targets`.
- Grafana provisions the EnergyFlow operations dashboard automatically.
- Check `raw.quarantine` for rejection reasons before investigating unexpected dbt row counts.
- If a Discord webhook is configured in `.env`, a failed flow posts an alert. Without it, the flow logs that notification was not sent and still fails visibly.

## Stop and recover

Use `docker compose down` to stop services while keeping named volumes. **Do not use `docker compose down -v`**, which deletes service data. Follow [ROLLBACK.md](ROLLBACK.md) to restore a consistent DuckDB/checkpoint pair. If a database or checkpoint is inconsistent, stop the scheduler before restoring either file.

## Known operational dependencies

- Public ingestion requires DNS and network access to RTE and Open-Meteo.
- Docker Desktop must be running to start the Compose platform.
- The local Discord webhook is optional and must be supplied privately in `.env` to deliver failure messages.
- The Metabase DuckDB plugin is community-maintained; the first data-source and dashboard setup is completed in the Metabase UI using the SQL files in `dashboard/queries/`.
