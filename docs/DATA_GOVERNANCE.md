# Data ownership, retention, privacy and lineage

| Data | Source owner | Local product owner | Contract retention | Notes |
| --- | --- | --- | --- | --- |
| Historical and recent electricity | RTE | EnergyFlow project team | 20 years (`P20Y`) | Public regional observations. |
| Hourly weather | Open-Meteo | EnergyFlow project team | 20 years (`P20Y`) | One representative city is used as a regional temperature proxy. |
| Rejected records | Original source; handled by EnergyFlow | EnergyFlow project team | 90 days (`P90D`) | Stored with a rejection reason and source payload in `raw.quarantine`. |

The source names, owners, retention values, and URLs are also recorded in `contracts/*.yml`.

## Privacy

The current RTE and Open-Meteo fields contain regional measurements, source timestamps, region codes, and weather proxy coordinates. The inspected schemas contain no personal identifiers, so no personal-data masking is currently required. If personal data is added later, it must be removed or masked before dbt Silver models can expose it.

## Retention limitation

The retention periods are documented in the contracts, but automatic deletion of aged raw or quarantined rows is **not implemented**. The team must review and add an explicit retention job before using this project for data subject to enforceable deletion requirements.

## Lineage

The end-to-end path is documented in [ARCHITECTURE.md](ARCHITECTURE.md): public APIs → Python/dlt → validated DuckDB Bronze → dbt Silver/Gold → a Gold-only DuckDB copy → Metabase. Prefect runs the daily update; Prometheus scrapes run duration, row counters, and source freshness.
