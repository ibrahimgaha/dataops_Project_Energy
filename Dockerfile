# The digest fixes the exact base image so rebuilds use the same starting point.
FROM python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install runtime dependencies first to reuse Docker layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Use a regular user so the project does not run as root in the container.
RUN useradd --create-home --uid 10001 energyflow \
    && mkdir -p /app/data \
    && chown -R energyflow:energyflow /app

COPY --chown=energyflow:energyflow check_environment.py .
COPY --chown=energyflow:energyflow ingestion ./ingestion
COPY --chown=energyflow:energyflow flows ./flows
COPY --chown=energyflow:energyflow contracts ./contracts
COPY --chown=energyflow:energyflow dbt ./dbt

USER energyflow

CMD ["python", "check_environment.py"]
