# EnergyFlow requirements checklist

Checked against the professor's Projet DataOps.docx and the user's request on 5 November 2026. Checked boxes mean Step 1 evidence only; unchecked boxes are future work, not completed features.

## Step 1 evidence

- [x] Read professor's document and distinguish mandatory Level 1 from advanced work.
- [x] Write three business questions: regional/time consumption; renewable production share; temperature versus consumption.
- [x] Verify live RTE schemas, counts, coverage, regional codes and a small export.
- [x] Verify Open-Meteo official schema/coverage/quotas and a live recent-weather response.
- [ ] Obtain a successful historical Open-Meteo response; current requests time out.
- [x] Document joins, approximations, idempotency, corrections and technical risks in STEP1_PLAN.md.
- [x] Inspect workspace and installed Python/Git/Docker/Compose without installing or overwriting work.
- [x] Create only Step 1 planning files and stop before Step 2.

## Sources and ingestion — Steps 4–6

- [ ] Use at least two real sources, including an automatically queried API and a source that changes daily.
- [ ] Use dlt for historical backfill and incremental loads.
- [ ] Store at least 1,000,000 distinct real historical observations in the warehouse; record a reproducible count.
- [ ] Support backfill by date, day by day, without duplicates.
- [ ] Demonstrate idempotency: running the same input twice leaves identical business rows.
- [ ] Handle old corrections, source priority, missing periods, API quotas and errors explicitly.
- [ ] Preserve raw API provenance in MinIO; use DVC for real reference datasets and test samples.

## DuckDB and dbt — Steps 7–8

- [ ] DuckDB runs warehouse SQL; separate dev.duckdb and prod.duckdb selected by dbt target.
- [ ] Bronze raw, Silver staging/intermediate and Gold marts.
- [ ] sources.yml entries for every raw source table, with dbt source freshness checks.
- [ ] A staging model per source table and intermediate models.
- [ ] At least eight dbt models total.
- [ ] Star schema: at least one fact and two dimensions.
- [ ] At least one incremental model for the large fact; refresh affected historical dates too.
- [ ] unique and not_null tests on every key; define a single fact key for the composite region/hour grain.
- [ ] relationships between fact and dimensions; accepted_values for closed lists.
- [ ] At least two singular dbt tests, e.g. complete hourly coverage and generation/share consistency.
- [ ] At least two dbt unit tests, e.g. source-priority resolution and MW-to-MWh aggregation. pytest alone does not satisfy this requirement.
- [ ] Describe every mart and every mart column; generate dbt docs and lineage.

## Contracts and publication — Steps 8, 12

- [ ] One YAML contract per source; plan historical RTE, recent RTE and weather contracts to cover all schemas explicitly.
- [ ] Include named data owner, schema, keys, units, accepted values, freshness and retention in each contract.
- [ ] Validate contracts in CI with datacontract-cli; use short Python validation functions at ingestion.
- [ ] Quarantine invalid inputs with payload, source, reason and rejection time; never silently drop failures.
- [ ] Block invalid data and failed/incomplete builds from the dashboard; preserve the last good publication.
- [ ] Test failure cases, duplicate reruns, missing data and source schema mismatches.

## Orchestration — Step 10

- [ ] Prefect scheduled daily ingestion, then dbt build, then trusted dashboard publication/refresh.
- [ ] Automatic retries with delay, bounded API timeouts and one writer run per environment.
- [ ] Failure alert and readable logs in the orchestration UI.
- [ ] Date parameters for rerunning historical days without duplicates.

## Git and CI/CD — Steps 3, 9

- [ ] Git branch per change and teammate-reviewed pull requests; no direct changes to main.
- [ ] DVC tracks reference datasets and test samples, with reproducible retrieval in CI.
- [ ] GitHub Actions on each PR: Python lint, pytest, source contract checks and dbt build on a real sample.
- [ ] A red PR cannot merge: required CI status checks enforced in repository rules, not just a workflow file.
- [ ] gitleaks runs in CI; no credentials or webhook URLs in Git, DVC samples or logs.
- [ ] Publish Docker images to GHCR on tags; pin release versions.
- [ ] Development and production configuration.
- [ ] Document and demonstrate rollback of image/config and compatible warehouse/dashboard state.

## Infrastructure — Steps 3, 13

- [ ] Docker Compose starts the complete platform with docker compose up after documented local setup.
- [ ] MinIO object storage with persistent volumes.
- [ ] .env.example with placeholders; actual secrets are supplied outside Git.
- [ ] DuckDB data, orchestration state, dashboard settings and metrics persist across restarts.
- [ ] Verify Metabase community connector compatibility and DuckDB file access/publication behavior.
- [ ] No paid account required; local containers suffice.

## Monitoring, security and governance — Steps 9, 11

- [ ] Prometheus and Grafana show duration, processed rows, rejected rows and observation freshness.
- [ ] Write freshness objectives, distinguish source observation time from loaded_at and monitor completeness.
- [ ] Discord or Slack alert reaches a human in an intentional failure test.
- [ ] Mask personal data if present; expected public measurements contain no personal fields, verified against actual input.
- [ ] Assign named source and mart owners; document retention periods for raw, quarantine, warehouse and logs.
- [ ] Document lineage from each API through raw, staging, intermediate and marts to dashboard charts.

## Dashboard and documentation — Steps 12–14

- [ ] Metabase answers all three business questions and reads only trusted marts.
- [ ] Label weather-region approximation, provisional data and renewable-share definition.
- [ ] README lets a new person clone and start the platform in one command after stated prerequisites.
- [ ] Architecture diagram and one-page ADR per important decision, including alternatives.
- [ ] Runbook covers API errors, quality failures, stale data, retries, backfill, restore and alert response.
- [ ] Game-day postmortem template, followed by a completed postmortem from an actual exercise.
- [ ] Final repository main state and v1.x tag correspond to the presentation.
- [ ] Prepare 20-minute presentation: 5 minutes architecture, 10 minutes live demo/repair, 5 minutes questions.
- [ ] Demonstrate a CI-blocked PR, quality gate, daily orchestration, monitoring and recovery.
- [ ] Each student can explain and change the entire pipeline in the individual practical exam.

## Professor's team process

- [ ] Team of 3 or 4; allocate ingestion, transformation, quality/CI and operations responsibilities.
- [ ] Rotate roles at session 8; each member works on at least two components.
- [ ] Each member contributes commits and reviews; retain Git evidence.

These are course process obligations, not features an assistant can complete on behalf of teammates.

## Advanced features intentionally deferred

The professor marks snapshots, enforced dbt model contracts, dbt utility packages/macros, dashboard exposures, slim CI, SQLFluff, Pandera ingestion validation, pre-commit, devcontainer/Codespaces, automatic OpenLineage/Marquez, Iceberg/lakehouse, micro-batching and AI as advanced options. They are not needed for the mandatory Level 1 scope. Incoming validation and documented lineage still remain mandatory. Basic last-good dashboard publication is needed to satisfy the reliability promise; a general write-audit-publish framework is unnecessary.
