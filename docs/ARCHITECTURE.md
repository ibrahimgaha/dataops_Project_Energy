# EnergyFlow architecture

```mermaid
flowchart LR
    RTE[RTE electricity API]
    Weather[Open-Meteo API]
    Prefect[Prefect daily flow]
    dlt[dlt ingestion and contract validation]
    Bronze[(DuckDB raw Bronze tables)]
    dbt[dbt Silver and Gold models]
    Warehouse[(DuckDB analytics marts)]
    Publish[Publish trusted marts]
    BI[(Read-only marts DuckDB file)]
    Metabase[Metabase dashboard]
    Prometheus[Prometheus]
    Grafana[Grafana]
    MinIO[MinIO-compatible Silo object store]
    CI[GitHub Actions and gitleaks]

    RTE --> Prefect
    Weather --> Prefect
    Prefect --> dlt --> Bronze --> dbt --> Warehouse --> Publish --> BI --> Metabase
    Prefect -->|run metrics| Prometheus --> Grafana
    Prefect -->|failure webhook| Discord[Discord]
    CI -. checks code and sample data .-> dlt
```

The analytical warehouse remains DuckDB. MinIO-compatible object storage is a separate infrastructure component and does not replace Bronze, Silver, or Gold. The dashboard file contains only Gold facts and dimensions.

## Source to dashboard lineage

1. RTE half-hourly history and quarter-hourly recent records, plus Open-Meteo hourly temperatures, are retrieved by the Python loaders.
2. dlt merges source records into `raw.energy_history`, `raw.energy_recent`, and `raw.weather_hourly` in `data/<env>.duckdb`.
3. `ingestion.validate_data` checks each batch against its YAML contract and stores rejected records in `raw.quarantine`.
4. dbt creates staging and intermediate models, then `analytics_marts.fct_energy_weather_hourly`, `mart_region_daily`, `dim_region`, and `dim_date`.
5. `ingestion.publish_marts` copies only these four Gold tables to `data/metabase/energyflow_marts.duckdb`.
6. Metabase reads that file from a read-only container mount. Dashboard SQL files use only these Gold tables.
