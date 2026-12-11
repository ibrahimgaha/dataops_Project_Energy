# EnergyFlow

French electricity production, consumption and weather DataOps platform.

EnergyFlow combines RTE electricity data with Open-Meteo weather, loads DuckDB with dlt, transforms and tests it with dbt, and prepares trusted Gold marts for Metabase.

## Current progress

- Step 1: requirements analysis and dataset investigation completed. The historical Open-Meteo endpoint that timed out in Step 1 responded during Step 5.
- Step 2: project structure created and checked.
- Step 3: Python environment, local Git/DVC and basic Docker startup configured. See the commands below.
- Step 4: the local warehouse contains 2,173,213 valid, unique historical RTE rows covering 2013-01-01 through 2026-08-31. This exceeds the one-million-row requirement.
- Step 5: the local weather warehouse contains 1,470,240 valid rows. ERA5 reaches 2026-11-30 and forecast records reach 2026-12-06.
- Step 6: incremental updates, correction windows and date-based backfill are implemented.
- Step 7: eight dbt models, an incremental hourly fact and dimensions are implemented. The 11 December dbt build passed all 78 results and produced 1,113,285 hourly facts and 46,398 daily summaries.
- Step 8: source contracts, input validation, quarantine and two dbt unit tests are implemented.
- Step 9: pull-request CI, sample-data dbt build, Compose validation, both Docker image builds, GHCR tag workflow, gitleaks scan and rollback instructions are configured; GitHub has not run these workflows for this branch.
- Step 10: the Prefect daily flow, retry policy, date backfills and optional Discord webhook are implemented; the scheduled deployment has not been run because Docker is stopped.
- Step 11: Prometheus metrics, alert rules and Grafana dashboard provisioning are configured; the services have not yet been started.
- Step 12: Metabase image and three trusted-mart SQL questions are prepared. The first setup and cards still need the UI; the community driver was built for Metabase 63 while the image is pinned to 64.11, so their compatibility is unverified.
- Step 13: Docker Compose and `start.ps1` define the platform services. The object-store image is the maintained Silo fork of MinIO; see ADR 0003.
- Step 14: full platform verification is pending because Docker Desktop is stopped and this execution environment cannot resolve the public data API hosts.

The warehouse snapshot is dated 2026-12-06. RTE recent data currently reaches 2026-12-05; weather forecasts reach 2026-12-06. A daily update attempt on 2026-12-11 could not reach RTE because DNS resolution failed, so data for 2026-12-07 through 2026-12-10 has not been verified or loaded. The `dbt source freshness` check therefore reports energy_recent and weather sources as stale. Counts above are read directly from the local DuckDB file, not generated sample data.

## Business questions

1. How does electricity consumption change by region and time?
2. What percentage of electricity production comes from renewable sources?
3. What is the relationship between temperature and electricity consumption?

## Project structure

```text
Dataops Project/
|-- README.md
|-- .github/workflows/
|   |-- ci.yml
|   `-- release.yml
|-- check_environment.py
|-- requirements-dev.txt
|-- requirements.txt
|-- pyproject.toml
|-- Dockerfile
|-- compose.yaml
|-- .env.example
|-- .gitignore
|-- .dockerignore
|-- .gitattributes
|-- .dvc/
|-- .dvcignore
|-- ingestion/
|   |-- ingest_energy.py
|   |-- ingest_weather.py
|   |-- update_data.py
|   |-- validate_data.py
|   |-- metrics.py
|   `-- publish_marts.py
|-- flows/
|-- dashboard/queries/
|-- dbt/
|   |-- dbt_project.yml
|   |-- profiles.yml
|   |-- models/
|   |   |-- sources.yml
|   |   |-- schema.yml
|   |   |-- staging/
|   |   |-- intermediate/
|   |   `-- marts/
|   `-- tests/
|-- contracts/
|   |-- energy_history.yml
|   |-- energy_recent.yml
|   `-- weather_hourly.yml
|-- tests/
|   |-- fixtures/ci_sample/
|   `-- test_*.py
|-- data/
|-- infrastructure/
|   |-- prometheus/
|   `-- grafana/
|-- metabase/
`-- docs/
```

| Folder | What belongs here | First used |
| --- | --- | --- |
| `ingestion/` | Python loaders for RTE historical electricity and Open-Meteo weather. | Step 4 |
| `flows/` | Prefect daily deployment, retry policy, backfill parameters and alert handling. | Step 10 |
| `ingestion/metrics.py` | Counters, run duration and source freshness for Prometheus. | Step 11 |
| `ingestion/publish_marts.py` | Copies only Gold models to the dashboard's read-only DuckDB file. | Step 12 |
| `dashboard/queries/` | Versioned SQL for the three required Metabase questions. | Step 12 |
| `infrastructure/` | Prometheus scrape/rules and Grafana datasource/dashboard provisioning. | Step 11 |
| `metabase/` | Metabase image with the community DuckDB connector. | Step 12 |
| `dbt/models/staging/` | SQL models that clean source fields and types. | Step 7 |
| `dbt/models/intermediate/` | SQL models that reconcile sources and aggregate electricity into hours. | Step 7 |
| `dbt/models/marts/` | Trusted fact, dimension and summary models for Metabase. | Step 7 |
| `dbt/tests/` | Two singular SQL tests; generic tests and two dbt unit tests are configured in YAML. | Step 8 |
| `contracts/` | YAML source contracts describing expected data, ownership and retention. | Step 8 |
| `tests/` | pytest tests for Python functions, such as `test_energy.py`. These are separate from dbt tests. | Step 4 |
| `data/` | Local DuckDB warehouse, checkpoint and published dashboard copy; ignored by Git. | Step 4 |
| `docs/` | Architecture, ADRs, runbook, governance and game-day postmortem template. | Steps 9-14 |

Empty folders contain a `.gitkeep` file. It is only a placeholder: Git tracks files rather than empty folders. It does not execute anything and can be removed when real files are added.

The root configuration files were added in Step 3. `.venv/`, `.env`, generated warehouse data and `.git/` are local working files and are omitted from this overview. GitHub Actions workflows are in `.github/workflows/`.

## Step 3 objective and files

Run a small Python program both on Windows and in Docker, with a separate development environment and safe Git defaults. This confirms that the future pipeline has a working place to run before we download data.

| File | Why it exists |
| --- | --- |
| `check_environment.py` | Validates dev/prod selection, checks that the data folder is writable and prints the future warehouse path. |
| `requirements-dev.txt` | Pins pytest, Ruff and DVC for local development. |
| `pyproject.toml` | Gives Ruff a Python 3.11 target and simple error/import checks. This does not make the project a Python package. |
| `.env.example` | Documents the environment setting; contains no credentials. |
| `.gitignore` | Excludes local configuration, Python caches and large generated data. |
| `.dockerignore` | Includes runtime code and excludes local data, secrets and generated files from the image. |
| `.gitattributes` | Keeps text line endings consistent across Windows and Linux. |
| `Dockerfile` | Builds a small Python image and runs the check as a regular user. The base-image digest fixes its exact contents. |
| `compose.yaml` | Defines the EnergyFlow flow, Prefect server, MinIO-compatible object storage, Prometheus, Grafana and Metabase. |
| `.dvc/`, `.dvcignore` | DVC metadata is present, but no remote DVC storage is configured. Small CI fixtures are versioned directly in Git. |

`.env` is ignored by Git and excluded from the Docker build context. Development tools stay in `.venv/`. The environment check itself uses Python's standard library; the image also installs runtime dependencies for the Prefect flow.

### Python setup on Windows

The existing Python 3.11 installation was used instead of changing the global Python 3.14 default. Both the virtual environment and the container use the Python 3.11 series; their patch versions can differ.

From the project folder, these commands reproduce the local setup. The first command creates `.venv` on a fresh checkout; it is already created on this computer.

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe check_environment.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pip check
```

On another computer, use the installed Python 3.11 executable to create `.venv`. Calling its Python directly avoids PowerShell activation-policy problems. In VS Code, use **Python: Select Interpreter** and select `.venv\Scripts\python.exe`.

The program should print the Python version, `Environment: dev`, a path ending in `data\dev.duckdb`, and `EnergyFlow environment check passed`. It does not create a DuckDB database or ingest data.

### Understanding the Python code

`main()` contains the startup check. `os.environ.get` reads `ENERGYFLOW_ENV`, defaulting to `dev`. A misspelled environment raises a visible error rather than selecting the wrong warehouse. `Path(__file__)` finds the data folder relative to the script, regardless of the terminal's current folder.

`TemporaryFile` checks write access without leaving test data behind. The `with` block closes and removes it automatically, even if an error occurs. The final `if __name__ == "__main__"` runs `main()` when you execute the file. There are no classes or application frameworks.

### Basic Docker startup

Docker Desktop must be running in Linux-container mode. Build and run the image's simple startup check:

```powershell
docker build -t energyflow:dev .
docker run --rm -e ENERGYFLOW_ENV=dev --mount "type=bind,source=$((Resolve-Path .\data).Path),target=/app/data" energyflow:dev
```

Expected result: `EnergyFlow environment check passed` and `/app/data/dev.duckdb` as the future warehouse path. This standalone check exits; Compose later runs the long-lived Prefect flow and supporting services. The first build downloads the Python base image; later builds reuse cached layers.

The volume `./data:/app/data` connects the Windows data folder to the container folder so future warehouse files can survive container replacement. Compose reads `ENERGYFLOW_ENV` from `.env` and passes it to Python. Local Python uses the PowerShell environment, not the `.env` file; no dotenv dependency is needed for this check.

To check production selection without changing `.env`:

```powershell
docker run --rm -e ENERGYFLOW_ENV=prod --mount "type=bind,source=$((Resolve-Path .\data).Path),target=/app/data" energyflow:dev
```

This should print `Environment: prod` and `/app/data/prod.duckdb`. An invalid value must exit with an error. This basic image check only selects a data path; Compose has the separate dev/prod settings for the running platform.

### Git and DVC

The repository is connected to the team's GitHub `origin` remote. Inspect staged and unstaged changes before committing or publishing them.

```powershell
git status --short
git diff --cached
.\.venv\Scripts\dvc.exe status
```

Git versions code and configuration. CI sample fixtures are small real-source examples stored in `tests/fixtures/ci_sample/`; the large local warehouse is ignored. A DVC remote is not configured, so DVC-backed sample storage is not currently in use. Never run `dvc add data` for the whole warehouse.

### Step 3 verification

The local environment check, Ruff, package consistency, and the Dockerfile startup check are separate checks. The full Compose runtime is documented in [the runbook](docs/RUNBOOK.md); it requires Docker Desktop to be running.

Step 3 used direct startup checks. The current pytest suite also covers ingestion, validation, incremental updates, metrics and dashboard publication.

## Step 4 historical RTE backfill

The loader downloads real half-hourly electricity data. It sends one bounded export request per calendar month in the selected range. Step 6 reduced the batch size after the earlier yearly export lost its connection. A shorter range, such as a day, requests only that range. [RTE historical dataset](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-cons-def/)

Give the command French calendar dates. Both dates on the command line are inclusive. The API filter uses the start of each range up to, but excluding, the start of the next range. Each timestamp is converted to UTC using its original offset. The original RTE date, hour, region, status and measurement fields remain available in Bronze. The loader checks the region and timestamp keys and fails on an empty export. Missing measurements remain missing.

RTE can give two local hour labels the same UTC timestamp at the spring clock change. When exactly one label matches the timestamp in France, the loader keeps that row and prints the number discarded. It stops on an unresolved duplicate. For example, RTE gave the Normandie labels `02:30` and `03:30` the same UTC time on 31 March 2013. The loader keeps the `03:30` measurement because the local clock skipped `02:30`.

dlt writes to `raw.energy_history` in `data/dev.duckdb` by default. The combination of region code and UTC timestamp identifies a row. A merge loads new rows and updates existing keys, so the same date range can be loaded again. dlt stages each batch as JSON Lines for DuckDB. If a run stops, restart from the failed batch or rerun the same range. The loader finishes any pending dlt package before submitting a new batch. Run one writer per warehouse file. The `loaded_at` field records the most recent load of each row.

From the project folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Load one real day to check the setup.
.\.venv\Scripts\python.exe -m ingestion.ingest_energy --env dev --start-date 2024-01-01 --end-date 2024-01-01

# Load the full planned historical interval.
.\.venv\Scripts\python.exe -m ingestion.ingest_energy --env dev --start-date 2013-01-01 --end-date 2025-12-31

.\.venv\Scripts\python.exe -m ruff check ingestion tests
.\.venv\Scripts\python.exe -m pytest -q
```

The sample day should load 576 rows. Rerunning it updates those keys without increasing the table count. The API reported 2,734,848 records across 12 regions for the full date range. The stored count can be lower because of the clock-label collisions described above. Confirm the actual count once the loader exits. The local database and dlt working state live under `data/`, which Git ignores.

```powershell
@'
import duckdb

with duckdb.connect("data/dev.duckdb", read_only=True) as connection:
    connection.sql("""
        SELECT count(*) AS total_rows,
               count(DISTINCT (code_insee_region, date_heure)) AS distinct_keys,
               count(DISTINCT code_insee_region) AS regions
        FROM raw.energy_history
    """).show()
'@ | .\.venv\Scripts\python.exe -
```

The total and distinct key counts should match. The million-row requirement counts historical observations in this table. dbt later groups valid observations to hourly energy before joining weather.

## Step 5 hourly weather ingestion

The loader fetches hourly temperature at 2 metres in degrees Celsius. It requests ERA5 for historical dates and uses the Forecast API's past dates for recent model estimates. ERA5 typically arrives about five days after the observation date. The recent command uses completed UTC days and labels its results `forecast`. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) · [Forecast API](https://open-meteo.com/en/docs)

The region map in `ingestion/ingest_weather.py` assigns one representative city to each of the 12 RTE region codes. Temperature represents the model grid near that city and serves as a regional proxy. The loader stores the city, requested coordinates and returned grid coordinates. [French government geographic API](https://geo.api.gouv.fr/decoupage-administratif/communes)

`prepare_rows` converts the response arrays into one row per region and UTC hour. It checks the location, units, timestamps and array lengths before a batch reaches DuckDB. Missing temperatures stay null and the log reports their count. dlt merges into `raw.weather_hourly` using region, UTC hour and weather source. This keeps the two sources traceable and makes reruns safe. The staging model gives ERA5 priority when both sources cover an hour. Open-Meteo data is attributed under CC BY 4.0. [Open-Meteo licence](https://open-meteo.com/en/licence)

Run from the project folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# One archive day across 12 regions, expected 288 rows.
.\.venv\Scripts\python.exe -m ingestion.ingest_weather --env dev --start-date 2024-01-01 --end-date 2024-01-01

# Full weather history. The extra UTC day covers the first local RTE hour.
.\.venv\Scripts\python.exe -m ingestion.ingest_weather --env dev --start-date 2012-12-31 --end-date 2025-12-31

# Seven completed UTC days, expected 2,016 rows.
.\.venv\Scripts\python.exe -m ingestion.ingest_weather --env dev --recent-days 7

.\.venv\Scripts\python.exe -m ruff check ingestion tests
.\.venv\Scripts\python.exe -m pytest -q
```

The archive command includes both endpoint dates. It makes requests of up to 84 days across the 12 locations, spacing request starts to stay within the free API rate budget. For a stopped backfill, restart at the first date of the failed batch. Run one writer at a time for the shared DuckDB file. [Open-Meteo request limits and weighted calls](https://open-meteo.com/en/pricing)

Weather joins to hourly electricity on `code_insee_region` and `hour_utc`. Electricity's half-hourly observations will be grouped into complete UTC hours in dbt. A weather row for the same hour can then attach once per region without duplicating electricity observations.

On 7 November 2026, the warehouse contained 1,367,712 unique ERA5 rows (31 December 2012 through 31 December 2025, inclusive) and 2,016 unique recent model rows (31 October through 6 November 2026). Both ranges covered all 12 regions and had zero missing temperatures. Rerunning the two-day ERA5 sample kept its count at 576. A read-only join for the 27 October 2024 RTE sample matched all 288 complete electricity hours once each. The historical RTE table still contains 631,224 rows.

## Step 6 incremental updates and backfill

The daily command loads completed days and rechecks an overlapping range for corrections. It saves its progress only after electricity, weather and the correction refreshes succeed. Run it from the project folder:

```powershell
.\.venv\Scripts\python.exe -m ingestion.update_data --env dev
```

On the first run, it requests the last seven completed French calendar days. Later runs start early enough to include every day since the last successful run, with an overlap of at least two days. This is an incremental date window with dlt merge loading. [dlt incremental loading](https://dlthub.com/docs/general-usage/incremental-loading)

The command checks RTE's current coverage and sends older dates to the historical dataset and newer dates to the recent dataset. Recent quarter-hourly records go into `raw.energy_recent`. Historical half-hourly records stay in `raw.energy_history`. A later dbt model will reconcile them at a common interval. If neither dataset covers a required boundary, the command fails visibly. RTE removes recent data as it publishes consolidations. [RTE recent dataset](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-tr/)

For weather, the command fetches enough full UTC days to cover each requested French day. It uses ERA5 through seven UTC days ago and recent model estimates after that cutoff. Both remain traceable in `raw.weather_hourly`, with `weather_source` included in the key.

Each daily run also refreshes the last 32 published historical electricity days and eight days of ERA5 ending seven days ago. When the historical publication boundary advances after an outage, the saved boundary expands the electricity refresh to include the newly consolidated dates. This brings delayed reanalysis and new electricity consolidations into the warehouse. Corrections earlier than these overlapping windows require an explicit backfill, including the previous year's definitive RTE revisions.

For a one-day repair, use `--date`. For an inclusive range, use `--start-date` and `--end-date`:

```powershell
# Reload one French calendar day from both sources.
.\.venv\Scripts\python.exe -m ingestion.update_data --env dev --date 2024-10-27

# Reload an inclusive date range.
.\.venv\Scripts\python.exe -m ingestion.update_data --env dev --start-date 2026-11-08 --end-date 2026-11-10

# Resume the separate, unfinished electricity backfill using smaller monthly exports.
.\.venv\Scripts\python.exe -m ingestion.ingest_energy --env dev --start-date 2016-01-01 --end-date 2025-12-31
```

Explicit backfills merge the requested dates without advancing the daily checkpoint. A sample from a distant year therefore cannot make the daily command skip an unprocessed period.

The file `data/update_state_dev.json` records the last successful daily date and historical electricity publication boundary. Production uses `data/update_state_prod.json`. The command writes a temporary file and replaces the checkpoint after all loads complete. If a request or load fails, the previous checkpoint remains available and rerunning the command merges the dates again. Keep these files with the warehouse when backing it up, and run one writer per environment.

The initial seven-day window bootstraps the daily process. The local snapshot now contains over two million valid unique historical RTE rows and weather through 6 December 2026. The most recent refresh attempt could not resolve the public RTE host, so the missing dates after the snapshot still need an online update. `data/update_state_dev.json` remains at 5 December 2026.

The relevant functions are short and separate. `energy_ranges` chooses the electricity source, `weather_ranges` converts calendar dates to UTC coverage, `update_range` calls the loaders, and `daily_update` handles overlap and successful progress. The existing loaders continue to perform the dlt merges. No additional dependencies were needed for this step.

Earlier verification on 11 November 2026 passed 20 pytest cases. The current verified snapshot is larger; use `python -m ingestion.check_coverage --env dev` for its present counts rather than the historical counts below:

| Raw table | Rows after Step 6 verification |
| --- | ---: |
| energy_history | 2,874,480 total (2,173,213 valid) |
| energy_recent | 107,616 |
| weather_hourly | 1,470,240 |

The saved daily checkpoint is 5 December 2026 and the saved historical publication boundary is 31 August 2026. Unit tests cover source boundaries, retention gaps, UTC date coverage, changed measurements, recovery of pending dlt packages, outage catch-up and checkpoint preservation after a failure.

## Step 7 dbt warehouse

The warehouse has eight dbt models across analytics_staging, analytics_intermediate and analytics_marts. The Gold layer contains dim_region, dim_date, fct_energy_weather_hourly and mart_region_daily. The fact has one row per region and UTC hour, and its date dimension uses the French calendar.

The models are documented in `dbt/models/schema.yml`, and `docs/ARCHITECTURE.md` shows their place in the pipeline.

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location dbt
..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
..\.venv\Scripts\dbt.exe build --profiles-dir .
..\.venv\Scripts\dbt.exe docs generate --profiles-dir . --static
Pop-Location
```

The 11 December 2026 build completed 8 models, 68 data tests and 2 unit tests (78 results, all passed). Source freshness is a separate check: it currently reports the recent RTE and weather sources stale because the saved snapshot ends on 6 December and DNS blocked the refresh. Generated dbt docs and lineage are in `dbt/target/static_index.html` after `dbt docs generate`.

The verified Gold counts are 12 regions, 5,087 calendar dates, 1,113,285 hourly facts and 46,398 region-day summaries. Partial observations are flagged in the fact and daily mart so consumers can filter them explicitly.

## Step 8 source contracts and quarantine

Three source contracts now validate required fields, identities, numeric values and source-specific rules. The loaders preserve rejection evidence in raw.quarantine and mark keyed raw records with their validation result. The dbt models carry those results through to the marts.

See `docs/DATA_GOVERNANCE.md` for data owners, retention and lineage, and `docs/RUNBOOK.md` for operational checks.

The current audit found 701,267 rejected rows in `energy_history` and no rejected rows in the saved `energy_recent` and weather tables. The historical source includes many missing nuclear measurements, so those records remain quarantined and are excluded from trusted marts. The two dbt unit tests verify hourly source reconciliation and ERA5 priority.

## Data layers

Bronze, Silver and Gold describe how trustworthy and useful the data is:

- **Bronze:** original source records loaded by dlt into DuckDB raw tables.
- **Silver:** cleaned and reconciled records built by staging and intermediate dbt models.
- **Gold:** tested fact tables, dimensions and summary marts used by the dashboard.

These are warehouse layers. We do not need three copies of the project or three separate data folders.

## Inspect the structure in PowerShell

From the project folder:

```powershell
Get-ChildItem -Force
Get-ChildItem -Directory
Get-ChildItem dbt -Directory -Recurse
```

Expected result: the project files and folders shown above, plus local working folders such as `.venv`. No ingestion or service is started by these inspection commands.

## Operations and project decisions

- [Architecture and lineage](docs/ARCHITECTURE.md)
- [Data governance](docs/DATA_GOVERNANCE.md)
- [Runbook](docs/RUNBOOK.md)
- [Rollback procedure](docs/ROLLBACK.md)
- [Game-day postmortem template](docs/GAME_DAY_POSTMORTEM_TEMPLATE.md)
- [Architecture decision records](docs/adr/)
- [Metabase questions](dashboard/README.md)

`start.ps1` creates local random credentials for the Compose services in the ignored `.env` file when needed. The local warehouse is currently a saved data snapshot; keeping daily data current requires internet access to RTE and Open-Meteo.
