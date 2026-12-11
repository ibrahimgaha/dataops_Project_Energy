# ADR 0001: Use DuckDB for the Level 1 warehouse

- Status: Accepted
- Date: 2026-11-05

## Context

The course requires the minimum Level 1 ELT architecture and a local warehouse that a student can inspect and run on Windows.

## Decision

Use one DuckDB file per environment. dlt writes raw source tables; dbt builds Silver and Gold models in the same file.

## Consequences

- The project has no separate warehouse server to install.
- Local runs and small CI fixtures are easy to reproduce.
- The project allows one writer per file. Prefect is configured for a single scheduled flow and the runbook warns against concurrent writers.
