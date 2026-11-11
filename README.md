# EnergyFlow

French electricity production, consumption and weather DataOps platform.

EnergyFlow is a university project built step by step with simple Python functions and SQL. It will combine RTE electricity data with Open-Meteo weather data, load DuckDB with dlt, transform and test it with dbt, and publish trusted results to Metabase.

## Current progress

- Step 1: requirements analysis and dataset investigation completed. The historical Open-Meteo endpoint that timed out in Step 1 responded during Step 5.
- Step 2: project structure created and checked.
- Step 3: Python environment, local Git/DVC and basic Docker startup configured. See the commands below.
- Step 4: historical RTE loader and partial backfill into DuckDB. The 2016 export stopped during download. Resume from 2016 to complete the planned electricity coverage.
- Step 5: the full planned Open-Meteo archive and a seven-day recent sample are loaded and verified.
- Step 6: incremental updates, correction windows and date-based backfill are implemented.
- Step 7: eight dbt models, an incremental hourly fact, dimensions and generated documentation are built and tested.
- Step 8: source contracts, input validation, quarantine and two dbt unit tests are implemented.
- Next, after approval: Step 9, GitHub Actions and CI/CD.

The basic environment check and both data loaders run locally. The remaining platform components will be added in their approved steps.

## Business questions

1. How does electricity consumption change by region and time?
2. What percentage of electricity production comes from renewable sources?
3. What is the relationship between temperature and electricity consumption?

## Project structure

```text
Dataops Project/
|-- README.md
|-- STEP1_PLAN.md
|-- STEP1_REQUIREMENTS.md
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
|   |-- validate_data.py
|   `-- update_data.py
|-- flows/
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
|   |-- test_energy.py
|   |-- test_weather.py
|   |-- test_validation.py
|   `-- test_updates.py
|-- data/
|-- infrastructure/
`-- docs/
```

| Folder | What belongs here | First used |
| --- | --- | --- |
| `ingestion/` | Python loaders for RTE historical electricity and Open-Meteo weather. | Step 4 |
| `flows/` | The daily Prefect workflow, later named `energy_flow.py`. | Step 10 |
| `dbt/models/staging/` | SQL models that clean source fields and types. | Step 7 |
| `dbt/models/intermediate/` | SQL models that reconcile sources and aggregate electricity into hours. | Step 7 |
| `dbt/models/marts/` | Trusted fact, dimension and summary models for Metabase. | Step 7 |
| `dbt/tests/` | Singular SQL tests: each query returns rows that break a rule. Generic and unit test definitions will live beside their models in YAML. | Step 8 |
| `contracts/` | YAML source contracts describing expected data, ownership and retention. | Step 8 |
| `tests/` | pytest tests for Python functions, such as `test_energy.py`. These are separate from dbt tests. | Step 4 |
| `data/` | Generated local DuckDB files and downloaded data. Later, small real test samples will be tracked with DVC. | Step 4 |
| `infrastructure/` | Prometheus, Grafana and other service configuration when required. | Step 11 |
| `docs/` | Architecture diagram, decision records, runbook and game-day postmortem. | As relevant steps are implemented |

Empty folders contain a `.gitkeep` file. It is only a placeholder: Git tracks files rather than empty folders. It does not execute anything and can be removed when real files are added.

The root configuration files were added in Step 3. `.venv/`, `.env` and `.git/` are local working files and are omitted from this overview. GitHub Actions workflows belong to Step 9.

## Step 3 objective and files

Run a small Python program both on Windows and in Docker, with a separate development environment and safe Git defaults. This confirms that the future pipeline has a working place to run before we download data.

| File | Why it exists |
| --- | --- |
| `check_environment.py` | Validates dev/prod selection, checks that the data folder is writable and prints the future warehouse path. |
| `requirements-dev.txt` | Pins pytest for Python tests, Ruff for linting and DVC for the professor's required data versioning. |
| `pyproject.toml` | Gives Ruff a Python 3.11 target and simple error/import checks. This does not make the project a Python package. |
| `.env.example` | Documents the environment setting; contains no credentials. |
| `.gitignore` | Excludes local configuration, Python caches and large generated data. |
| `.dockerignore` | Allows only the startup script and build files into the current Docker build context. |
| `.gitattributes` | Keeps text line endings consistent across Windows and Linux. |
| `Dockerfile` | Builds a small Python image and runs the check as a regular user. The base-image digest fixes its exact contents. |
| `compose.yaml` | Defines one service, passes the environment name and mounts the local data folder. |
| `.dvc/`, `.dvcignore` | Generated by DVC initialization. Actual reference samples and their storage will be configured later. |

`.env` was copied locally from `.env.example`. Git ignores it and the Docker build context excludes it. Development tools and the ingestion packages stay in `.venv/`. The startup container uses Python's standard library.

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

Docker Desktop must be running in Linux-container mode. Copy the example only if `.env` does not already exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose up --build --abort-on-container-exit --exit-code-from energyflow
```

Expected result: the same success message, with `/app/data/dev.duckdb` as the future warehouse path. The container exits with code 0 because this step runs a check, not a continuously running service. The first build downloads the Python base image; later builds reuse cached layers.

The volume `./data:/app/data` connects the Windows data folder to the container folder so future warehouse files can survive container replacement. Compose reads `ENERGYFLOW_ENV` from `.env` and passes it to Python. Local Python uses the PowerShell environment, not the `.env` file; no dotenv dependency is needed for this check.

To check production selection without changing `.env`:

```powershell
docker compose run --rm -e ENERGYFLOW_ENV=prod energyflow
```

This should print `Environment: prod` and `/app/data/prod.duckdb`. An invalid value must exit with an error. At this stage, dev/prod only selects the future path; full deployment configuration will grow with the platform.

### Git and DVC

The local repository was initialized on `setup/development-environment`. No commit, remote or GitHub publication was created. DVC initialization may stage its own metadata automatically; inspect both staged and unstaged changes.

```powershell
git status --short
git diff --cached
.\.venv\Scripts\dvc.exe status
```

Git versions code and configuration; DVC will version small real reference samples without placing their contents directly in Git. The professor requires reviewed pull requests for changes to main. The first commit and shared GitHub repository still need the team's agreed workflow. Never run `dvc add data` for the whole warehouse; choose explicit reference samples in a later step.

### Step 3 verification

Checks cover local dev/prod startup, rejection of invalid environment values, write access to the data directory, Ruff linting, installed-package consistency, Git ignore behavior, DVC initialization and actual Docker startup. The exact run results are recorded in `docs/STEP3_VERIFICATION.md`.

Step 3 used direct startup checks. The pytest suite begins with the Step 4 ingestion tests.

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

The total and distinct key counts should match. The million-row requirement counts historical observations in this table. Future dbt models will check measurement coverage and prepare the data for the weather join.

## Step 5 hourly weather ingestion

The loader fetches hourly temperature at 2 metres in degrees Celsius. It requests ERA5 for historical dates and uses the Forecast API's past dates for recent model estimates. ERA5 typically arrives about five days after the observation date. The recent command uses completed UTC days and labels its results `forecast`. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) · [Forecast API](https://open-meteo.com/en/docs)

The region map in `ingestion/ingest_weather.py` assigns one representative city to each of the 12 RTE region codes. Temperature represents the model grid near that city and serves as a regional proxy. The loader stores the city, requested coordinates and returned grid coordinates. [French government geographic API](https://geo.api.gouv.fr/decoupage-administratif/communes)

`prepare_rows` converts the response arrays into one row per region and UTC hour. It checks the location, units, timestamps and array lengths before a batch reaches DuckDB. Missing temperatures stay null and the log reports their count. dlt merges into `raw.weather_hourly` using region, UTC hour and weather source. This keeps the two sources traceable and makes reruns safe. When both sources cover an hour, a later dbt model should choose ERA5 before joining. Open-Meteo data is attributed under CC BY 4.0. [Open-Meteo licence](https://open-meteo.com/en/licence)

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

The initial seven-day window bootstraps the daily process. The unfinished Step 4 electricity history and the 2026 weather dates preceding the daily windows still need their explicit historical backfills before full-period analysis.

The relevant functions are short and separate. `energy_ranges` chooses the electricity source, `weather_ranges` converts calendar dates to UTC coverage, `update_range` calls the loaders, and `daily_update` handles overlap and successful progress. The existing loaders continue to perform the dlt merges. No additional dependencies were needed for this step.

Verification on 11 November 2026 passed all 20 pytest cases, Ruff linting and the package consistency check. The real one-day backfill and repeated daily runs left unique keys and stable counts in all three tables:

| Raw table | Rows after Step 6 verification |
| --- | ---: |
| energy_history | 649,656 |
| energy_recent | 8,064 |
| weather_hourly | 1,373,184 |

The saved daily checkpoint is 10 November 2026 and the saved historical publication boundary is 31 August 2026. Unit tests cover source boundaries, retention gaps, UTC date coverage, changed measurements, recovery of pending dlt packages, outage catch-up and checkpoint preservation after a failure.

## Step 7 dbt warehouse

The warehouse has eight dbt models across analytics_staging, analytics_intermediate and analytics_marts. The Gold layer contains dim_region, dim_date, fct_energy_weather_hourly and mart_region_daily. The fact has one row per region and UTC hour, and its date dimension uses the French calendar.

Read [the Step 7 dbt guide](docs/STEP7_DBT.md) for the file list, model explanations, schema diagram, incremental logic and data coverage limitations.

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location dbt
..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
..\.venv\Scripts\dbt.exe build --profiles-dir .
..\.venv\Scripts\dbt.exe docs generate --profiles-dir . --static
Pop-Location
```

The build creates eight models and runs 68 data tests. The four source freshness checks passed on 11 November 2026. Generated documentation and lineage are available in dbt/target/static_index.html.

The verified Gold counts are 12 regions, 5,062 calendar dates, 186,180 valid hourly facts and 7,760 region-day summaries. Of those summaries, 44 are marked as partial days. Existing source gaps and missing measurements reduce the valid joined count. The Step 7 guide records the breakdown.

## Step 8 source contracts and quarantine

Three source contracts now validate required fields, identities, numeric values and source-specific rules. The loaders preserve rejection evidence in raw.quarantine and mark keyed raw records with their validation result. The dbt models carry those results through to the marts.

See [the Step 8 data-quality guide](docs/STEP8_DATA_QUALITY.md) for the file list, code explanations, ownership and retention policy, audit results and PowerShell commands.

The existing warehouse audit found 262,825 historical electricity records that fail the contract. Recent electricity and weather had no violations in the audited data. The two native dbt unit tests verify hourly source reconciliation and ERA5 priority.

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

## Planning documents

- [Step 1 analysis and project plan](STEP1_PLAN.md): verified sources, join strategy, row-count estimates, technical risks and the fourteen-step plan.
- [Requirements checklist](STEP1_REQUIREMENTS.md): mandatory features and their acceptance checks.

The local `.env` contains only the environment name. Every implementation step ends with relevant checks and approval before the next step.
