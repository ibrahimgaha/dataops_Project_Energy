# Step 3 setup verification

Verified on 5 November 2026. Only Python, local version control and the basic Docker environment were configured. Historical ingestion has not started.

## Installed tools used

| Tool | Verified version or state |
| --- | --- |
| Local project Python | 3.11.4, from the existing Python311 installation |
| Container Python | 3.11.18, from the digest-pinned Python image |
| Git | 2.43.0.windows.1 |
| Docker CLI and engine | 29.1.3 |
| Docker Compose | v2.40.3-desktop.1 |
| pytest | 9.2.0 |
| Ruff | 0.17.3 |
| DVC | 3.67.1 |

The global Python 3.14 installation was not changed. Development packages were installed only in the project's `.venv`. Docker Desktop was started using its CLI. VS Code's command-line executable is available; the user can select the project interpreter using the README instructions.

## Checks and results

| Check | Observed result |
| --- | --- |
| Local Python startup, dev | Exit 0; printed the dev environment and future dev.duckdb path. |
| Local Python startup, prod | Exit 0; printed the prod environment and future prod.duckdb path. |
| Local invalid or empty environment | Exit 1 with an explicit ValueError. |
| Data-directory write access | Temporary file could be written and automatically removed locally and inside Docker. |
| Ruff check | All checks passed. |
| Ruff format check | check_environment.py was already formatted. |
| pip check after installation completed | No broken requirements found. |
| pytest command availability | Printed pytest 9.2.0. No test-suite pass is claimed. |
| Compose configuration | docker compose config --quiet succeeded. |
| Docker build | Built energyflow:dev successfully using the pinned base-image digest. |
| Compose dev startup | Success message; container exited 0. |
| Docker prod startup | Success message and /app/data/prod.duckdb; exited 0. |
| Docker invalid environment | Exited with an explicit ValueError, as expected. |
| Container user | Image configuration reports energyflow, rather than root. |
| Git initialization | Local setup/development-environment branch; no commit or remote was created. |
| Git ignored paths | .env, .venv/, data/example.duckdb and .dlt/secrets.toml matched ignore rules. Hypothetical paths were checked without creating them. |
| Git trackable paths | .env.example and data/.gitkeep were not ignored. |
| DVC initialization and status | Initialized successfully; status confirms no data or pipelines tracked yet. |
| Source-data check | data/ contains only its original .gitkeep. No warehouse was created. |

The local environment checks ran the actual program in subprocesses with dev, prod, invalid and empty environment values. They checked exit codes and expected messages. These are direct setup checks; application pytest tests will start with ingestion, where data-processing behavior exists to test.

## Re-run the main checks

From the project folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe check_environment.py
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check check_environment.py
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest --version
.\.venv\Scripts\dvc.exe status
docker compose config --quiet
docker compose up --build --abort-on-container-exit --exit-code-from energyflow
docker compose run --rm -e ENERGYFLOW_ENV=prod energyflow
```

To verify the negative case, run the command below separately. A nonzero exit and the message `ENERGYFLOW_ENV must be 'dev' or 'prod'.` are the expected result.

```powershell
docker compose run --rm -e ENERGYFLOW_ENV=invalid energyflow
```

## Remaining scope

- GitHub repository setup, team reviews, commits, CI and image publication remain future work.
- DVC is initialized, but no sample dataset, remote or data-versioning workflow has been added yet.
- The container is a startup check only. MinIO, dbt, Prefect, monitoring and Metabase will be added at their planned steps.
- Historical Open-Meteo access remains unresolved from Step 1 and must succeed before weather ingestion.
- Direct development dependencies are version-pinned; a complete transitive lock is not part of this basic setup.
- Step 4 requires user approval before any RTE download or ingestion begins.
