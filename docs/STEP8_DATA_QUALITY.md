# Step 8 contracts validation and quarantine

EnergyFlow validates incoming records before loading them into Bronze. It records rejected payloads and their reasons in raw.quarantine. Validation results travel with keyed source records, so a bad correction can invalidate an older fact when dbt next builds the marts.

## Files

| File | Purpose |
| --- | --- |
| contracts/energy_history.yml | Historical RTE contract with 30-minute timestamps and publication statuses. |
| contracts/energy_recent.yml | Recent RTE contract with 15-minute timestamps and real-time status. |
| contracts/weather_hourly.yml | Contract for hourly rows extracted from Open-Meteo responses. |
| ingestion/validate_data.py | Plain Python field checks, quarantine persistence and existing-data audit. |
| ingestion/ingest_energy.py | Validates fetched energy records and records clock-label conflicts. |
| ingestion/ingest_weather.py | Records malformed responses and validates extracted weather rows. |
| tests/test_validation.py | Input validation, duplicate rejection history, invalid keys and repair-path checks. |
| dbt/models/unit_tests.yml | Two native dbt unit tests with small isolated fixtures. |
| dbt staging, intermediate and fact models | Carry validation results and prevent rejected records from reaching marts. |

The existing generic dbt tests and two singular SQL tests continue to run.

## Contract contents

The three files use Open Data Contract Standard v3.1.0. Each describes the required fields, their logical types and the composite primary key. Required measurements must be finite numbers. Numeric strings are accepted because RTE publishes historical wind values as text. Region codes and publication statuses use explicit allowed lists.

Timestamps require an offset and must align to the source interval in UTC. Consumption must be nonnegative. Source generation can be signed, as observed in the actual RTE history. The weather contract requires a temperature between -90 and 60 degrees Celsius and geographic coordinates within latitude/longitude bounds. Response-level checks also verify units, location IDs, grid proximity, array lengths and the exact sequence of hours.

The project-specific limits are declared under the standard's customProperties entries. The short Python validator reads those entries directly. datacontract lint checks the contract format, and the Python code checks actual record values.

RTE and Open-Meteo are named as source owners. EnergyFlow project team is the local maintainer. The documented retention policy is twenty years for locally stored source records and ninety days for quarantine events. These are retention policies for the project. Automatic expiry is separate operational work.

When changing a rule, update the contract version, lint the contract, audit the existing warehouse and rebuild dbt. A contract change must be applied to already loaded history as well as new requests.

## How validation and quarantine work

1. validate_batch reads the source contract and checks the required values.
2. Each rejected payload gets a SHA-256 rejection ID derived from its source, contract version and payload. Repeating the same rejection keeps one event.
3. Keyed records receive validation_error and validated_at metadata. Bronze preserves their source values, including invalid measurements.
4. A missing or invalid identity stops the batch after preserving rejection evidence. A malformed response also stops the batch.
5. Staging exposes the current validation result. The intermediate model marks rejected energy intervals incomplete. The fact excludes rejected weather and incomplete electricity.

The quarantine table contains rejection_id, source_name, reason, payload, rejected_at and contract_version. payload contains JSON text of the rejected record or response. Ingestion metadata is excluded from its identity so a retry cannot create a new rejection just because the processing time changed.

Quarantine is a rejection history. After a corrected record is accepted, its earlier rejected payload remains available for investigation. The current source record's validation_error determines whether it can contribute to a mart.

For records with valid identities, invalid measurements are logged and processing can continue. Missing identities and structurally invalid responses raise visible errors. The incremental update checkpoint advances only when its loaders complete successfully.

## Existing history

The audit command checks the already loaded Bronze tables. It streams records in batches, updates their validation metadata and saves rejection events. This brings earlier project steps under the same rules.

The audit preserves loaded_at and writes validated_at separately. Staging uses the later of those two timestamps for incremental change detection. Validating an old row can therefore remove an older fact if the row fails a new rule. Source freshness continues to use observation timestamps.

Existing records must be audited once after installing Step 8. A fresh ingestion through the updated loaders writes the metadata itself. Unvalidated records are excluded from the marts.

## Run the checks in PowerShell

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# UTF-8 lets the contract CLI print its status symbols in Windows terminals.
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\datacontract.exe lint contracts/energy_history.yml
.\.venv\Scripts\datacontract.exe lint contracts/energy_recent.yml
.\.venv\Scripts\datacontract.exe lint contracts/weather_hourly.yml

# Apply the contracts to existing raw records.
.\.venv\Scripts\python.exe -m ingestion.validate_data --env dev

.\.venv\Scripts\python.exe -m ruff check ingestion tests
.\.venv\Scripts\python.exe -m pytest -q

Push-Location dbt
..\.venv\Scripts\dbt.exe build --profiles-dir .
..\.venv\Scripts\dbt.exe docs generate --profiles-dir . --static
Pop-Location
```

Expected results are three valid contract files, an audit count for each raw table, passing Python tests, and a dbt build with 68 data tests and two unit tests. The dbt unit tests verify source priority, MW-to-MWh conversion and the choice of ERA5 over a newer provisional estimate.

To inspect the rejection counts:

```powershell
@'
import duckdb
with duckdb.connect("data/dev.duckdb", read_only=True) as connection:
    connection.sql("""
        SELECT source_name, count(*) AS rejection_events
        FROM raw.quarantine
        GROUP BY source_name
    """).show()
'@ | .\.venv\Scripts\python.exe -
```

## Audit result

The audit checked 649,656 historical electricity records, 8,064 recent electricity records and 1,373,184 weather records. It found 262,825 rejected historical electricity records. It found no contract violations in the loaded recent electricity or weather data.

These historical rejections mainly concern missing or unparseable generation values such as ND. Their original values and rejection reasons are available in quarantine. The Gold fact retains 186,180 valid joined hours from the loaded coverage.

The source backfill gaps recorded in earlier steps remain relevant to analysis. Quarantine documents data quality, while date coverage must also be completed and checked.

Verification passed all three contract lint checks, 33 Python tests, 68 dbt data tests and both dbt unit tests. Ruff and the installed-package consistency check also passed.

An isolated warehouse check ran the ingestion-to-mart path with an invalid energy correction and a finite temperature outside the contract's range. Both were quarantined and excluded from the fact. Repeating the same rejected energy payload kept one rejection event. Repairing the inputs restored the fact while preserving the rejection history. A separate real one-day backfill passed the updated validation path.

## References

- [Data Contract CLI and the supported contract standard](https://cli.datacontract.com/)
- [dbt unit tests](https://docs.getdbt.com/docs/build/unit-tests)
