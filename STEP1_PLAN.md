# EnergyFlow Step 1 analysis and project plan

Checked on 5 November 2026. This is a design and verification report only. No pipeline, repository structure, dependencies or Docker services have been created.

## Objective and scope

Build the professor's mandatory Level 1 ELT platform with readable Python functions and simple SQL. RTE and Open-Meteo supply actual public data. dlt loads Bronze, dbt builds Silver and Gold in DuckDB, and Metabase answers the three business questions from validated marts.

The professor's document was read from `C:/Users/Aziz/Downloads/Projet DataOps.docx`. Its requirements are project specifications; the user's instruction to stop after each approved step controls our work. See STEP1_REQUIREMENTS.md for the requirements checklist.

## Verified sources

### RTE historical energy

- Dataset: `eco2mix-regional-cons-def`.
- API base: `https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-regional-cons-def`.
- Metadata and schema: GET the API base. Records: append `/records`. Bulk JSON: append `/exports/json`.
- Live aggregate result: 2,874,816 rows; earliest timestamp `2013-01-01T00:00:00+01:00`; latest `2026-08-31T22:30:00+01:00`.
- The human-readable description says January 2021, but the live records and custom metadata support 2013. Use live counts, not the page description, to establish coverage.
- Historical cadence: half-hourly; publisher says the dataset refreshes daily. Consolidated measurements arrive around mid-month M+1; definitive revisions arrive in the following year.
- Live grouping found 12 regions, each with 239,568 records. Codes: 11, 24, 27, 28, 32, 44, 52, 53, 75, 76, 84, 93. This excludes Corsica and overseas regions; do not label results as all French territory.
- Public requests succeeded without a key. Published quota: 50,000 API calls per user per month. No precise requests-per-second limit was established; use sequential requests and respect HTTP 429 and Retry-After.
- Licence in metadata: Etalab Open Licence 2.0; retain attribution.

### RTE recent energy

- Dataset: `eco2mix-regional-tr`, using the same API base pattern.
- Live aggregate result: 76,032 rows, spanning `2026-08-31T23:00:00+01:00` to `2026-11-05T23:45:00+01:00`.
- Quarter-hourly records, with hourly publication updates. The publisher removes recent records as consolidated records become available, so this is not a durable historical archive.
- The maximum timestamp can include the remainder of the current day. A timestamp alone does not prove a usable measurement exists; reject future/incomplete measurements before publication.
- The live coverage is a snapshot, not a guarantee of continuous or complete data. Check the boundary between historical and recent records during ingestion.

### Important energy columns

| Source column | Purpose and handling |
| --- | --- |
| `code_insee_region`, `libelle_region` | Stable region code and readable name; keep codes as text. |
| `date_heure` | Authoritative timestamp, parsed with its offset and converted to UTC. |
| `date`, `heure` | Keep original labels for traceability; do not construct keys from them. |
| `nature` | Distinguish definitive, consolidated and real-time data. |
| `consommation` | Electricity consumption power in MW. |
| `thermique`, `nucleaire` | Thermal and nuclear generation in MW. |
| `eolien`, `solaire`, `hydraulique`, `bioenergies` | Generation used in the renewable-share proxy. |
| `pompage`, `ech_physiques` | Pumping and regional exchanges; signed values can be legitimate. |
| `stockage_batterie`, `destockage_batterie` | Preserve storage fields; storage discharge is not renewable generation by itself. |
| `eolien_terrestre`, `eolien_offshore` | Historical schema includes these; do not add them to the already combined `eolien` total. |

Historical `eolien` is TEXT while recent `eolien` is INT. Recent `pompage` and battery fields are TEXT; historical equivalents are INT. Parse explicitly and quarantine unparseable required values. Never replace unknown generation with zero automatically. TCO/TCH fields exist but are unnecessary for the first dashboard: TCO is a share of consumption, not a share of generation. Unexplained `column_30` and `column_68` are not business fields.

### Open-Meteo weather

- Historical endpoint: `https://archive-api.open-meteo.com/v1/archive`.
- Recent endpoint: `https://api.open-meteo.com/v1/forecast`.
- Minimal parameters: latitude, longitude, hourly=temperature_2m, timezone=UTC; archive also requires start_date and end_date.
- Keep temperature in degrees Celsius; store requested coordinates, returned grid coordinates, region code, UTC time, model/source and ingestion time.
- Historical documentation provides hourly ERA5 from 1940 and ERA5-Land from 1950, with about five days' delay. Plan to use ERA5 consistently for historical temperature.
- Recent endpoint supports past_days. A live request for Paris with past_days=2 and forecast_days=1 returned 72 hourly values, 3–5 November 2026, GMT, temperature in degrees Celsius. The first value was 9.8 degrees Celsius. This verifies access and the response shape, not temperature accuracy.
- Archive sample requests timed out, including an explicit ERA5 request. Historical parameters/schema/coverage were verified in official documentation; a successful live historical response remains an acceptance gate before Step 5 ingestion. Do not claim historical weather has been downloaded.
- Free non-commercial access requires no key. Published limits: 600 calls/minute, 5,000/hour, 10,000/day; pricing also lists 300,000/month. Long ranges and multiple locations/models/variables can count as multiple calls. Throttle sequential monthly requests, cache successful responses and respect 429 responses.
- There is no offset pagination: the response contains hourly arrays for the requested dates. Check that time and value arrays have equal lengths. Split the backfill into calendar months per location for resumability.
- Weather is provider-produced reanalysis/model output based on observations, not our generated data and not a direct regional thermometer measurement. Recent past-days values are archived model output; label them provisional and replace with ERA5 when available.
- Attribute Open-Meteo and the underlying weather provider under the applicable CC BY terms.

## Reaching one million real rows

Live timestamp-filtered requests confirmed:

| Historical local-year interval | RTE source rows |
| --- | ---: |
| 2021-01-01 through 2025-12-31 | 1,051,776 |
| 2013-01-01 through 2025-12-31 | 2,734,848 |

Choose 2013–2025 for the initial backfill. It provides about 1,367,424 region-hour observations after combining pairs of half-hours. This gives headroom even in the hourly fact table. The five-year option passes the raw-row requirement but produces only about 526,000 hourly facts.

These are source counts and expected aggregates, not proof of a loaded warehouse. At Step 4, measure actual distinct valid `(region_code, timestamp_utc)` rows. At Step 7, verify complete hourly groups and the actual fact count. Never count duplicated loads, dimensions, technical dlt tables or multiplying joins toward the million-row claim.

Explore records pagination is limited to 100 records per non-grouped request and a window around 10,000 records. Do not paginate a multi-million-row dataset with a growing offset. Use date-filtered exports, which avoid this window.

A live `/exports/json?where=date="2024-01-01"&limit=-1` request returned exactly 576 records (12 regions x 48 half-hours). The simplest backfill is one daily energy export at a time, fed into dlt. Approximately 4,748 day requests cover the chosen 13 years. Weather needs approximately 1,872 month/location requests, subject to weighted quota accounting. Historical dates are configuration, not hardcoded in ingestion functions.

## Joining energy and weather

1. Use the 12 verified RTE regions. Keep one explicit representative city coordinate per region in a small reference table, reviewed before Step 5. Map each weather request directly to its region code.
2. This is a city/grid-cell temperature proxy for a region, not a spatially averaged regional temperature. Name and explain the approximation in documentation and the dashboard. Do not imply precise regional weather coverage or a causal temperature effect.
3. Convert energy timestamps to UTC; request weather in UTC. Use Europe/Paris only for display/calendar analysis. UTC avoids duplicate keys during daylight-saving changes.
4. Aggregate historical half-hours and recent quarter-hours into complete UTC hours, then join on `(region_code, hour_utc)`. Do not repeat one hourly weather value across several fact rows.
5. First reconcile source priority for each half-hour interval: definitive > consolidated > real-time. Real-time quarter-hours are combined into complete half-hours before this comparison. Do not mix incomplete sources or double count overlapping history.
6. Average equal-duration MW readings to get hourly mean MW. Approximate MWh as SUM(MW x interval_hours); never SUM half-hour MW and call it MWh. Document RTE sampling assumptions.
7. Require two valid half-hours, or four quarter-hours after normalization, and one valid weather value for a trusted joined hour. Report missing/rejected hours explicitly; do not hide gaps with an inner join alone or fabricate observations.

Renewable-share proxy: 100 x (wind + solar + hydro + bioenergy generation) / (thermal + nuclear + wind + solar + hydro + bioenergy generation). Use energy-weighted totals for longer periods and NULL for a zero denominator. Hydro can include pumped-storage generation, and aggregated bioenergy is not a perfect renewable breakdown. Label the result as a proxy using RTE categories. Exclude exchanges, pumping consumption and battery discharge from the generation denominator. Check signed generation and definition changes before enforcing blanket nonnegative/range rules.

## Daily updates and safe publication

Proposed schedule: 07:00 UTC daily, with one active run per environment.

1. Re-fetch recent energy days, resuming from the last successful covered date with a short overlap. Detect outages longer than the recent-source retention window and backfill from consolidated history where possible; alert on unresolved gaps.
2. Refresh recently consolidated months when published. Re-fetch the previous year's historical data after definitive revisions; use source metadata changes plus a documented reconciliation schedule. A strict timestamp watermark cannot detect old corrections.
3. Refresh recent weather with past_days; replace provisional temperature with ERA5 after its publication delay using an overlapping window and the same natural key. Do not ingest future forecast hours into historical marts.
4. Merge dlt rows using dataset plus region and UTC source timestamp as the raw identity; retain source quality and loaded_at. At Silver/Gold choose one preferred observation for each business interval. Rerunning a date must update existing rows rather than append duplicates.
5. Validate contracts, quarantine invalid rows with their original payload and reason, then run freshness, completeness checks and dbt build. An incremental fact must recompute affected date ranges, including corrections older than the latest date.
6. Publish dashboard data only if required checks pass; otherwise keep the previous good publication and send a Discord failure alert. Preserve the failed input and logs for diagnosis.

Freshness targets to implement: daily successful publication within 36 hours; latest complete energy and provisional weather no older than 36 hours; ERA5 no older than seven days. Historical-source freshness must reflect its slower consolidation cadence. Measure both load time and observation time: reloading old data must not make stale observations appear fresh.

## Simplest architecture

```mermaid
flowchart LR
    R[RTE history and recent API] --> D[dlt Python ingestion]
    W[Open-Meteo APIs] --> D
    D --> M[MinIO raw response archive]
    D --> B[DuckDB Bronze raw tables]
    B --> V[Contract validation and quarantine]
    V --> S[dbt Silver staging and intermediate]
    S --> G[dbt Gold star schema and marts]
    G --> T[Required tests and freshness gate]
    T --> P[Published DuckDB file containing only trusted marts]
    P --> MB[Metabase]
    F[Prefect daily flow retries logs alerts] --> D
    F --> S
    F --> T
    F --> O[Prometheus metrics and Grafana]
```

DuckDB remains the Level 1 warehouse, with dev.duckdb and prod.duckdb. MinIO stores replayable raw responses and backups; no Iceberg/lakehouse is needed. Serialize ingestion and dbt connections because ordinary embedded DuckDB file access does not allow independent reader and writer processes to share a writing file freely.

Metabase uses a self-hosted community DuckDB connector, not a built-in supported driver. Pin a tested connector/Metabase/DuckDB combination. Give Metabase a read-only published file containing only marts. During publication, close its connection (a controlled service restart is acceptable), replace the file after validation and reconnect. This simple daily refresh avoids file locks and exposes no Bronze/Silver tables. Prototype connector compatibility before dashboard work; restarting can briefly interrupt the dashboard. Keep the last good file for recovery. Do not add a second warehouse engine to solve this.

Eight planned dbt models:

| Layer | Model | Purpose |
| --- | --- | --- |
| Silver | stg_energy_history | Clean historical source types and keys. |
| Silver | stg_energy_recent | Clean recent source types and keys. |
| Silver | stg_weather | Clean weather and source priority. |
| Silver | int_energy_hourly | Reconcile RTE sources and form complete hours. |
| Gold | dim_region | Region names and documented weather locations. |
| Gold | dim_date | French calendar attributes keyed by date. |
| Gold | fct_energy_weather_hourly | Incremental fact at region/hour grain with dimension keys. |
| Gold | mart_region_daily | Daily consumption, production and renewable-share totals. |

The hourly fact supports the temperature scatter plot and time-of-day analysis; the daily mart supports region/time and production-mix charts. dbt source definitions cover all raw tables. Keep Python ingestion tests separate from the required dbt unit tests.

## Technical risks and checks

- Archive weather access has not yet succeeded: recheck before implementation, with bounded retries. Do not substitute artificial data.
- Sparse measurements, text numeric fields, signed pumping, null generation and unexpected fields need explicit contract handling. Source contract changes must fail visibly.
- UTC boundaries and RTE source overlap can duplicate or lose measurements. Test DST transitions, completeness and source priority.
- Older revisions require reprocessing affected fact partitions; a max-date-only incremental model is insufficient.
- Metabase connector compatibility, file locks and safe publication require an early small integration check.
- Docker CLI 29.1.3 and Compose v2.40.3 are installed, but the Docker Linux engine was unreachable during this check. Git 2.43.0.windows.1 and Python 3.14.8 are available. The Windows py launcher reported no registered installations. VS Code and package compatibility are not yet checked. Install nothing in Step 1; select and verify a compatible project Python in Step 3.
- The workspace was empty when inspected; no existing work was overwritten. No application tests exist yet.
- Free APIs have no availability guarantee; cache raw responses in MinIO, use bounded retries and retain a last good dashboard.

## Approval-based project plan

| Step | Deliverable and acceptance check |
| --- | --- |
| 1 | This analysis and checklist; record unresolved source checks honestly. |
| 2 | Minimal project folders and responsibilities; no ingestion yet. |
| 3 | Verify tools, Python environment, Git/DVC and basic Docker startup. |
| 4 | Historical dlt loader; real row count, provenance and rerun checks. |
| 5 | Verify archive access; weather loader and explicit region proxy map. |
| 6 | Incremental loading, correction handling and date backfill without duplicates. |
| 7 | DuckDB layers, eight dbt models, dimensions, incremental fact and documentation. |
| 8 | Source contracts, quarantine, generic/singular/unit tests and publication gate. |
| 9 | PR CI, DVC sample data, gitleaks, GHCR tags and rollback configuration. |
| 10 | Prefect daily schedule, retries, UI logs, backfill and failure hook. |
| 11 | Prometheus/Grafana metrics, freshness targets, alert verification and governance. |
| 12 | Metabase connector and three business questions using trusted marts. |
| 13 | One-command full Compose deployment and final operational documentation. |
| 14 | Full real-data acceptance tests, game-day repair/postmortem and exam preparation. |

Each step will list files, explain its code, provide PowerShell commands, run its relevant checks, report results and stop for approval. Step 2 has not started.

## Reproduce the read-only checks in PowerShell

```powershell
$base = 'https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-regional-cons-def'
$summary = [uri]::EscapeDataString('min(date_heure) as first_date,max(date_heure) as last_date,count(*) as row_count')
Invoke-RestMethod -Uri "$base/records?select=$summary&limit=1" -TimeoutSec 30

$filter = [uri]::EscapeDataString('date_heure >= date''2013-01-01T00:00:00+01:00'' and date_heure < date''2026-01-01T00:00:00+01:00''')
(Invoke-RestMethod -Uri "$base/records?where=$filter&limit=1" -TimeoutSec 30).total_count

$day = [uri]::EscapeDataString('date="2024-01-01"')
@(Invoke-RestMethod -Uri "$base/exports/json?where=$day&limit=-1" -TimeoutSec 30).Count

Invoke-RestMethod -Uri 'https://api.open-meteo.com/v1/forecast?latitude=48.8566&longitude=2.3522&hourly=temperature_2m&past_days=2&forecast_days=1&timezone=UTC' -TimeoutSec 30

# This archive request timed out during Step 1; success is still to be verified.
Invoke-RestMethod -Uri 'https://archive-api.open-meteo.com/v1/archive?latitude=48.8566&longitude=2.3522&start_date=2024-01-01&end_date=2024-01-01&hourly=temperature_2m&timezone=UTC&models=era5' -TimeoutSec 30
```

Expected snapshot results: 2,734,848 rows for the fixed historical interval, 576 records for the selected day, and hourly weather arrays with matching lengths. Live totals/latest dates change. A bad trial using ordering comparisons on the text `date` field returned IncompatibleTypesInComparisonFilter; the corrected range query above uses typed `date_heure` literals and passed.

## Official references

- [RTE historical dataset](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-cons-def/) and [live schema](https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-regional-cons-def).
- [RTE recent dataset](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-tr/) and [live schema](https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-regional-tr).
- [Explore API reference and pagination/export limits](https://help.opendatasoft.com/apis/ods-explore-v2/).
- [Open-Meteo historical documentation](https://open-meteo.com/en/docs/historical-weather-api), [recent API documentation](https://open-meteo.com/en/docs), [quotas and weighted calls](https://open-meteo.com/en/pricing), [terms](https://open-meteo.com/en/terms).
- [Metabase DuckDB connector status](https://www.metabase.com/data-sources/duckdb), [connector instructions](https://github.com/motherduckdb/metabase_duckdb_driver), [DuckDB embedded concurrency](https://duckdb.org/docs/2.0/connect/concurrency).
