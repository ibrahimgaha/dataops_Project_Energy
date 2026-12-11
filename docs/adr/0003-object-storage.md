# ADR 0003: Keep the required MinIO-compatible local object store

- Status: Accepted with implementation note
- Date: 2026-12-11

## Context

The course specification requests MinIO. MinIO Community Edition is archived and its former images are no longer a maintained deployment choice.

## Decision

Use the maintained `pgsty/silo` image, a community-maintained MinIO fork that preserves the S3 and `MINIO_*` configuration interfaces. Keep the Compose service named `minio` so the course architecture remains familiar.

## Consequences

- The local service remains compatible with familiar MinIO credentials and console routes.
- It is technically Silo rather than the archived upstream MinIO Community Edition. This deviation is explicit and should be confirmed with the professor if they require the upstream product by name.
- EnergyFlow's current ingestion still writes to DuckDB; object storage is present as infrastructure but is not yet a dlt destination or data backup target.
