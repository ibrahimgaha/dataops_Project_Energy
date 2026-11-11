# Step 7 DuckDB layers and dbt models

EnergyFlow now transforms the real API records into a star schema. Each fact describes one region during one UTC hour. The daily summary reports how many valid hours were available, so a partial day can be identified before interpreting its total.

## Files and responsibilities

| File under dbt/ | Responsibility |
| --- | --- |
| dbt_project.yml | Project name, model folders, schemas and materializations. |
| profiles.yml | Separate dev.duckdb and prod.duckdb connections. |
| models/sources.yml | Raw table definitions and observation freshness limits. |
| models/schema.yml | Model descriptions, mart column descriptions and generic tests. |
| models/staging/stg_energy_history.sql | Historical electricity names, numeric types and source priority. |
| models/staging/stg_energy_recent.sql | Recent electricity in the same column structure. |
| models/staging/stg_weather.sql | One temperature source per region/hour, preferring ERA5. |
| models/intermediate/int_energy_hourly.sql | Source reconciliation and energy calculations at hourly grain. |
| models/marts/dim_region.sql | Region names and representative weather locations. |
| models/marts/dim_date.sql | French calendar dates and expected day lengths. |
| models/marts/fct_energy_weather_hourly.sql | Incremental hourly fact with energy and temperature. |
| models/marts/mart_region_daily.sql | Daily energy totals, temperature, renewable share and coverage. |
| tests/assert_hourly_energy_matches_fact.sql | Checks the fact's consumption against interval calculations. |
| tests/assert_daily_coverage_and_share.sql | Checks day coverage indicators and energy-weighted shares. |

The root requirements.txt pins dbt Core 1.12.6 and dbt-duckdb 1.11.1. The existing Python functions continue to load Bronze data.

## Warehouse layers

| Layer | DuckDB schema | Contents |
| --- | --- | --- |
| Bronze | raw | Original API measurements and ingestion metadata. |
| Silver | analytics_staging | Views that rename fields and make types consistent. |
| Silver | analytics_intermediate | A view that reconciles electricity sources into hours. |
| Gold | analytics_marts | Two dimension tables, an incremental fact and a daily summary. |

dbt's default schema naming adds the target schema, analytics, before each configured model schema. Both environments use the same SQL and schema names in their own warehouse files. This project uses dbt's built-in schema naming.

```mermaid
flowchart LR
    H[raw.energy_history] --> SH[stg_energy_history]
    R[raw.energy_recent] --> SR[stg_energy_recent]
    W[raw.weather_hourly] --> SW[stg_weather]
    SH --> E[int_energy_hourly]
    SR --> E
    E --> F[fct_energy_weather_hourly]
    SW --> F
    SH --> DR[dim_region]
    SR --> DR
    SW --> DR
    E --> DD[dim_date]
    F --> M[mart_region_daily]
    DD --> M
```

The fact references dim_region through region_code and dim_date through date_day. Generic relationships tests check both links.

## How the SQL works

Staging uses TRY_CAST for numeric fields. For example, RTE's wind field sometimes contains ND. TRY_CAST makes that missing value explicit as null. The raw value remains available for the data-quality work in Step 8.

Recent electricity readings cover 15 minutes and historical readings cover 30 minutes. The intermediate model first groups readings into half-hours. It ranks source versions for each region and half-hour, preferring definitive, then consolidated, then recent measurements. ROW_NUMBER assigns that preference within each group. It then combines two half-hours into an hour.

A complete hour needs every expected source interval and all seven required measurements: consumption and six generation categories. Each power reading in MW is multiplied by its duration in hours to approximate energy in MWh. For example, 100 MW for each of two half-hours contributes 50 + 50 = 100 MWh. The calculation assumes the reported power represents its source interval.

The weather staging view also uses ROW_NUMBER, preferring ERA5 when both weather sources cover the same region and UTC hour. The fact joins on region_code and hour_utc. This keeps one weather value attached to one energy observation.

Fact keys use region code and UTC hour. French local hours can repeat at the autumn clock change, so hour_local is a display and grouping field. date_day is the French calendar date. dim_date accounts for French days containing 23, 24 or 25 hours.

Production is thermal + nuclear + wind + solar + hydro + bioenergy. The renewable proxy is wind + solar + hydro + bioenergy. Hydro may include pumped-storage generation and the bioenergy category is aggregated. Exchanges, pumping consumption and battery discharge are excluded from these generation totals. The charts must describe this measure as a proxy based on RTE categories.

The daily model calculates renewable share from sums of energy. An average of hourly percentages would give a different result when hourly production varies. A zero production denominator yields a null share.

Signed source generation measurements remain visible in staging. The fact excludes hours whose aggregate renewable proxy falls outside zero through total production, along with incomplete energy or missing/nonfinite temperature. Values are never clipped to zero. Daily valid_hours and is_complete_day describe the coverage of the retained facts. A day without any valid joined hour has no daily-summary row.

## Incremental behavior

The first build creates all available valid facts. Later builds compare energy and weather loaded_at timestamps with the most recent fact built_at timestamp. A newly loaded correction can therefore refresh an old observation date.

The fact uses dbt's delete+insert strategy with fact_id as its unique key. A changed hour replaces its previous row. The short post_hook then deletes invalid candidate rows. This also removes an existing fact if a new correction makes that hour incomplete. Without this deletion, an old valid value could survive a later invalid correction.

Raw records are updated through the ingestion commands. If raw records are physically deleted, or SQL transformation rules change, run dbt build --full-refresh. Normal incremental detection relies on the ingestion loaded_at timestamp and one warehouse writer at a time. After a historical backfill, a regular build can pick up the refreshed old records.

## Freshness checks

Freshness uses observation timestamps. Reloading an old observation cannot make its observation date fresh.

| Source check | Warning | Error |
| --- | --- | --- |
| Historical RTE | 90 days | 120 days |
| Recent RTE | 24 hours | 36 hours |
| Recent weather | 24 hours | 36 hours |
| ERA5 weather | 7 days | 8 days |

Historical RTE has a longer window because publication follows consolidation. Weather is one physical raw table, but sources.yml defines separate filtered checks for ERA5 and forecast rows. Fresh recent estimates therefore cannot conceal a stale ERA5 archive.

## Run from PowerShell

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location dbt

..\.venv\Scripts\dbt.exe debug --profiles-dir .
..\.venv\Scripts\dbt.exe source freshness --profiles-dir .
..\.venv\Scripts\dbt.exe build --profiles-dir .
..\.venv\Scripts\dbt.exe docs generate --profiles-dir . --static

Pop-Location
```

Expected results are a successful DuckDB connection, four passing source freshness checks, eight built models and 68 passing data tests. The ordinary build uses the incremental fact strategy after the first build.

For a complete rebuild, run inside dbt/:

```powershell
..\.venv\Scripts\dbt.exe build --profiles-dir . --full-refresh
```

The profiles file defaults to ../data relative to the current working directory. Run dbt inside its project folder as shown above. ENERGYFLOW_DATA_DIR can override that directory, for example for a container mount or an isolated test warehouse.

The default target is dev. Use --target prod to select prod.duckdb after loading its raw sources with the production ingestion commands. No credentials are required for either local file.

Generated documentation is available in dbt/target/static_index.html. Open that file in a browser to inspect model descriptions, column definitions and lineage. The generated catalog and manifest also live under target/. Git ignores generated documentation and dbt logs.

## Business questions

| Question | Models and fields |
| --- | --- |
| Consumption by region and time | Join the hourly fact or daily summary to dim_region and dim_date. Use consumption_mwh and French calendar attributes. |
| Renewable production share | Use renewable_share_pct and its documented generation-category proxy. |
| Temperature and consumption | Compare temperature_c and consumption_mwh at the same region-hour grain. The relationship is descriptive and uses a city-based temperature proxy. |

Before comparing complete daily totals, filter is_complete_day or label partial days. provisional_hours reports hours containing recent RTE measurements or forecast temperature estimates.

## Scope and remaining work

Step 8 adds source contracts, ingestion quarantine and the two required dbt unit tests. See the Step 8 data-quality guide for validation metadata and audit commands.

The source warehouse still has the unfinished electricity backfill and older 2026 weather gaps described in the README. The fact count reflects the actual valid join. Full historical coverage requires completing those ingestion ranges.

## Verification on 11 November 2026

- The full build and a subsequent incremental build both passed all 68 data tests, including the two singular SQL checks.
- All four source freshness checks passed.
- A repeated incremental build preserved the fact count and the checksum of its business measures.
- An isolated sample warehouse verified historical electricity and ERA5 priority, old-date corrections, new historical-hour insertion, invalid-hour removal and repair. Its final incremental results matched a full rebuild.
- Generated documentation includes all eight models and describes every column in the four marts.

| Gold model | Rows |
| --- | ---: |
| dim_region | 12 |
| dim_date | 5,062 |
| fct_energy_weather_hourly | 186,180 |
| mart_region_daily | 7,760 |

The intermediate layer contains 326,844 observed region-hours. Of these, 131,417 are incomplete and 195,427 have complete electricity measurements. Among the complete hours, 9,216 lack a matching temperature and 31 fall outside the renewable proxy's aggregate bounds. The remaining 186,180 hours reach the fact table. The daily mart identifies 7,716 complete days and 44 partial days.

These counts describe the loaded source data. Source gaps remain visible through the coverage fields and the intermediate layer.
