# ADR 0002: Use one representative city per RTE region

- Status: Accepted
- Date: 2026-11-05

## Context

Open-Meteo returns point weather observations, while RTE electricity records are aggregated by administrative region.

## Decision

Use a documented representative city and its coordinates as the temperature proxy for each RTE region. Store the city and requested/returned grid coordinates with the hourly values.

## Consequences

- The energy and weather join can use the same INSEE region and UTC hour.
- Temperature is an approximation for a region, not a region-wide average. Dashboard interpretation must say so.
