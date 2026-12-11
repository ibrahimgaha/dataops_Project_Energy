# ADR 0004: Give Metabase a read-only Gold-only DuckDB file

- Status: Accepted
- Date: 2026-12-11

## Context

The user-facing dashboard must not query raw or quarantined inputs. The project warehouse is an embedded DuckDB file.

## Decision

After `dbt build`, copy only the Gold fact, daily mart, and two dimension tables into `data/metabase/energyflow_marts.duckdb`. Mount that directory read-only in Metabase. Use the community DuckDB driver and keep dashboard SQL under version control.

## Consequences

- The dashboard has no Bronze or Silver tables to query.
- It reads a consistent published copy rather than sharing the actively written warehouse file.
- The community connector is not officially supported by Metabase and must be verified when the Metabase version changes.
- The current connector release is built for Metabase 63 while the image uses Metabase 64.11 LTS. This pair has not been runtime-tested, so the dashboard remains unverified until the Docker image is built and the connection is tested.
