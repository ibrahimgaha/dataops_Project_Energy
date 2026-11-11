# The digest fixes the exact base image so rebuilds use the same starting point.
FROM python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Use a regular user so the project does not run as root in the container.
RUN useradd --create-home --uid 10001 energyflow \
    && mkdir /app/data \
    && chown energyflow:energyflow /app/data

COPY check_environment.py .

USER energyflow

CMD ["python", "check_environment.py"]
