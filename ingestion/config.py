"""Shared environment and warehouse directory settings for EnergyFlow."""

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]


def get_environment(explicit=None):
    environment = explicit or os.environ.get("ENERGYFLOW_ENV", "dev")
    if environment not in ("dev", "prod"):
        raise ValueError("ENERGYFLOW_ENV must be 'dev' or 'prod'")
    return environment


def get_data_dir():
    configured = os.environ.get("ENERGYFLOW_DATA_DIR")
    if not configured:
        return PROJECT_DIR / "data"
    path = Path(configured)
    return path if path.is_absolute() else (PROJECT_DIR / path).resolve()
