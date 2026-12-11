"""Validate source records, preserve rejection events and audit existing Bronze tables."""

import argparse
import hashlib
import json
import tempfile
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path

import duckdb
import yaml

from ingestion.config import PROJECT_DIR, get_data_dir, get_environment
from ingestion.metrics import record_validation_batch

SOURCE_NAMES = ("energy_history", "energy_recent", "weather_hourly")
METADATA = {"loaded_at", "validation_error", "validated_at"}


def read_contract(source):
    if source not in SOURCE_NAMES:
        raise ValueError(f"Unknown contract source: {source}")
    path = PROJECT_DIR / "contracts" / f"{source}.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def custom_rules(field):
    return {rule["property"]: rule["value"] for rule in field.get("customProperties", [])}


def contract_fields(contract):
    return {field["name"]: field for field in contract["schema"][0]["properties"]}


def field_error(value, field):
    if value is None:
        return "required value is missing" if field.get("required") else None
    rules = custom_rules(field)
    kind = field["logicalType"]
    if kind not in ("string", "number", "timestamp"):
        raise ValueError(f"Unsupported contract field type: {kind}")
    try:
        if kind == "string":
            if not isinstance(value, str) or not value.strip():
                return "expected nonempty text"
        elif kind == "number":
            if isinstance(value, bool) or not isfinite(float(value)):
                return "expected a finite number"
            value = float(value)
        elif kind == "timestamp":
            value = value if isinstance(value, datetime) else datetime.fromisoformat(value)
            if value.utcoffset() is None:
                return "timestamp needs a UTC offset"
            value = value.astimezone(UTC)
            interval = rules["interval_minutes"]
            if value.minute % interval or value.second or value.microsecond:
                return f"timestamp must align to {interval} minutes"
    except (TypeError, ValueError, OverflowError):
        return f"cannot parse {kind}"
    if "allowed_values" in rules and value not in rules["allowed_values"]:
        return "value is outside the allowed list"
    if "minimum" in rules and value < rules["minimum"]:
        return f"value is below {rules['minimum']}"
    if "maximum" in rules and value > rules["maximum"]:
        return f"value is above {rules['maximum']}"
    return None


def record_errors(record, fields):
    if not isinstance(record, dict):
        return {"record": "expected an object"}
    errors = {}
    for name, field in fields.items():
        error = field_error(record.get(name), field)
        if error:
            errors[name] = error
    return errors


def source_payload(value):
    if isinstance(value, dict):
        return {
            key: source_payload(item)
            for key, item in value.items()
            if key not in METADATA and not key.startswith("_dlt")
        }
    if isinstance(value, list):
        return [source_payload(item) for item in value]
    return value


def rejection(source, record, reason, version, rejected_at):
    record = source_payload(record)
    payload = json.dumps(
        record,
        sort_keys=True,
        ensure_ascii=False,
        default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value),
    )
    identity = hashlib.sha256((source + "\n" + version + "\n" + payload).encode()).hexdigest()
    return {
        "rejection_id": identity,
        "source_name": source,
        "reason": reason,
        "payload": payload,
        "rejected_at": rejected_at.isoformat(),
        "contract_version": version,
    }


def ensure_quarantine(connection):
    connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS raw.quarantine (
            rejection_id VARCHAR PRIMARY KEY,
            source_name VARCHAR NOT NULL,
            reason VARCHAR NOT NULL,
            payload VARCHAR NOT NULL,
            rejected_at TIMESTAMPTZ NOT NULL,
            contract_version VARCHAR NOT NULL
        )
    """)


def save_rejections(rejected, data_dir, environment):
    data_dir.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(data_dir / f"{environment}.duckdb")) as connection:
        connection.begin()
        ensure_quarantine(connection)
        if rejected:
            unique_rows = {}
            for row in rejected:
                unique_rows.setdefault(row["rejection_id"], row)
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", suffix=".jsonl", dir=data_dir, delete=False
                ) as temporary:
                    temporary_path = Path(temporary.name)
                    for row in unique_rows.values():
                        temporary.write(json.dumps(row, ensure_ascii=False) + "\n")
                connection.execute(
                    """
                    INSERT INTO raw.quarantine
                    SELECT rejection_id, source_name, reason, payload,
                           rejected_at::TIMESTAMPTZ, contract_version
                    FROM read_json(?, columns={
                        'rejection_id': 'VARCHAR', 'source_name': 'VARCHAR', 'reason': 'VARCHAR',
                        'payload': 'VARCHAR', 'rejected_at': 'VARCHAR',
                        'contract_version': 'VARCHAR'
                    })
                    ON CONFLICT (rejection_id) DO NOTHING
                """,
                    [str(temporary_path)],
                )
            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)
        connection.commit()


def quarantine_response(source, payload, reason, data_dir, environment):
    version = read_contract(source)["version"]
    row = rejection(source, payload, reason, version, datetime.now(UTC))
    save_rejections([row], data_dir, environment)


def validate_batch(rows, source, data_dir, environment):
    contract = read_contract(source)
    fields = contract_fields(contract)
    primary_key = [name for name, field in fields.items() if field.get("primaryKey")]
    now = datetime.now(UTC)
    marked, rejected = [], []
    invalid_identity = False
    for record in rows:
        errors = record_errors(record, fields)
        reason = "; ".join(f"{field}: {error}" for field, error in errors.items())
        if errors:
            rejected.append(rejection(source, record, reason, contract["version"], now))
        if "record" in errors or any(field in errors for field in primary_key):
            invalid_identity = True
            continue
        marked.append({**record, "validation_error": reason or None, "validated_at": now})
    # Persist rejection evidence even when an invalid key prevents the raw load.
    save_rejections(rejected, data_dir, environment)
    record_validation_batch(source, len(rows), len(rejected))
    print(
        f"Contract {source}: {len(rows) - len(rejected):,} valid, {len(rejected):,} rejected",
        flush=True,
    )
    if invalid_identity:
        raise ValueError(f"{source}: invalid record identity; see raw.quarantine")
    return marked


def audit_source(connection, source, data_dir):
    """Stream existing records and stage only rejection metadata in a JSONL file."""
    contract = read_contract(source)
    fields = contract_fields(contract)
    connection.execute(
        f"ALTER TABLE raw.{source} ADD COLUMN IF NOT EXISTS validation_error VARCHAR"
    )
    connection.execute(
        f"ALTER TABLE raw.{source} ADD COLUMN IF NOT EXISTS validated_at TIMESTAMPTZ"
    )
    now = datetime.now(UTC)
    rejected_count = 0
    total = 0
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".jsonl", dir=data_dir, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            result = connection.execute(f"SELECT * FROM raw.{source}")
            columns = [column[0] for column in result.description]
            batch = result.fetchmany(5000)
            while batch:
                for values in batch:
                    record = dict(zip(columns, values, strict=True))
                    total += 1
                    errors = record_errors(record, fields)
                    if errors:
                        reason = "; ".join(f"{key}: {value}" for key, value in errors.items())
                        row = rejection(source, record, reason, contract["version"], now)
                        row["row_id"] = record["_dlt_id"]
                        temporary.write(json.dumps(row, ensure_ascii=False) + "\n")
                        rejected_count += 1
                batch = result.fetchmany(5000)
        apply_audit(connection, source, temporary_path, rejected_count, now)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    print(f"Audited {source}: {total:,} records, {rejected_count:,} rejected", flush=True)


def apply_audit(connection, source, path, rejected_count, now):
    connection.begin()
    connection.execute(f"UPDATE raw.{source} SET validation_error = NULL, validated_at = ?", [now])
    if rejected_count:
        connection.execute(
            """
            CREATE OR REPLACE TEMP TABLE audit_rejections AS
            SELECT * FROM read_json(?, columns={
                'rejection_id':'VARCHAR', 'source_name':'VARCHAR', 'reason':'VARCHAR',
                'payload':'VARCHAR', 'rejected_at':'VARCHAR', 'contract_version':'VARCHAR',
                'row_id':'VARCHAR'
            })
        """,
            [str(path)],
        )
        connection.execute(f"""
            UPDATE raw.{source} AS raw_record SET validation_error = rejected.reason
            FROM audit_rejections AS rejected WHERE raw_record._dlt_id = rejected.row_id
        """)
        connection.execute("""
            INSERT INTO raw.quarantine
            SELECT rejection_id,source_name,reason,payload,rejected_at::TIMESTAMPTZ,contract_version
            FROM audit_rejections ON CONFLICT (rejection_id) DO NOTHING
        """)
    connection.commit()


def audit_warehouse(data_dir, environment):
    with duckdb.connect(str(data_dir / f"{environment}.duckdb")) as connection:
        connection.execute("SET TimeZone='UTC'")
        ensure_quarantine(connection)
        for source in SOURCE_NAMES:
            audit_source(connection, source, data_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", choices=["dev", "prod"])
    args = parser.parse_args()
    environment = get_environment(args.env)
    audit_warehouse(get_data_dir(), environment)


if __name__ == "__main__":
    main()
