# Environments and Rollback Procedure

## Development vs. Production Configuration

EnergyFlow isolates environments using `ENERGYFLOW_ENV` (`dev` or `prod`) and `ENERGYFLOW_DATA_DIR`:

| Setting | Development (`dev`) | Production (`prod`) |
| --- | --- | --- |
| `ENERGYFLOW_ENV` | `dev` (default) | `prod` |
| DuckDB warehouse | `<DATA_DIR>/dev.duckdb` | `<DATA_DIR>/prod.duckdb` |
| Daily update checkpoint | `<DATA_DIR>/update_state_dev.json` | `<DATA_DIR>/update_state_prod.json` |
| dbt target (`dbt/profiles.yml`) | `dev` | `prod` |

Rules:
- Never test experimental changes against `prod.duckdb`.
- Run only one writer process at a time per DuckDB warehouse file.
- Keep `.env` out of Git; store only variable names and safe placeholders in `.env.example`.

## Pre-Release Backup (Before Deploying a New Tag to Production)

1. Ensure no ingestion or dbt process is running.
2. Copy both the production database and its checkpoint together so they remain consistent:
   ```powershell
   $stamp = Get-Date -Format "yyyyMMdd_HHmmss"
   New-Item -ItemType Directory -Force -Path "backups\$stamp" | Out-Null
   Copy-Item "data\prod.duckdb" "backups\$stamp\prod.duckdb"
   if (Test-Path "data\update_state_prod.json") {
       Copy-Item "data\update_state_prod.json" "backups\$stamp\update_state_prod.json"
   }
   ```

## Rollback Procedure

### 1. Roll back the application / container image

1. Identify the previous stable Git tag (e.g. `v1.0.0`):
   ```powershell
   git tag --sort=-v:refname
   ```
2. Pin the deployment to the previous immutable GHCR image tag (for example, `ghcr.io/<owner>/<repo>:v1.0.0`) or check out the previous tag locally:
   ```powershell
   git checkout v1.0.0
   ```
3. If a bad commit was merged to `main`, revert it through a pull request rather than rewriting history:
   ```powershell
   git revert <bad-commit-sha>
   ```

### 2. Roll back the production warehouse and checkpoint

If a release corrupted Gold marts or advanced the checkpoint incorrectly:

1. Stop scheduled runs and containers using `prod.duckdb`.
2. Restore the pre-release backup pair (`prod.duckdb` and `update_state_prod.json`):
   ```powershell
   Copy-Item "backups\<stamp>\prod.duckdb" "data\prod.duckdb" -Force
   Copy-Item "backups\<stamp>\update_state_prod.json" "data\update_state_prod.json" -Force
   ```
3. Re-run the dbt build and verify tests pass on the restored warehouse:
   ```powershell
   Push-Location dbt
   ..\.venv\Scripts\dbt.exe build --target prod --profiles-dir .
   Pop-Location
   ```
4. If only specific dates need repair without full restore, run an idempotent date-range replay after rolling back code:
   ```powershell
   .\.venv\Scripts\python.exe -m ingestion.update_data --env prod --start-date YYYY-MM-DD --end-date YYYY-MM-DD
   ```
