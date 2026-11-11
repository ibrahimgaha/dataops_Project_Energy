"""Check basic startup without downloading data or creating a warehouse."""

import os
import platform
import tempfile
from pathlib import Path


def main():
    environment = os.environ.get("ENERGYFLOW_ENV", "dev")
    if environment not in ("dev", "prod"):
        raise ValueError("ENERGYFLOW_ENV must be 'dev' or 'prod'.")

    data_folder = Path(__file__).resolve().parent / "data"
    data_folder.mkdir(exist_ok=True)

    # Fail immediately if the future warehouse folder cannot be written to.
    # The temporary file is removed automatically when the check finishes.
    with tempfile.TemporaryFile(dir=data_folder) as temporary_file:
        temporary_file.write(b"EnergyFlow startup check")
        temporary_file.flush()

    print(f"Python: {platform.python_version()}")
    print(f"Environment: {environment}")
    print(f"Future warehouse: {data_folder / f'{environment}.duckdb'}")
    print("EnergyFlow environment check passed. No data has been ingested.")


if __name__ == "__main__":
    main()
