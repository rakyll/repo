"""Data loading, table alias resolution, and type inference for DataSQL."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable, Sequence

_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(
    r"^[+-]?(?:\d+\.\d*|\.\d+|\d+[eE][+-]?\d+|\d+\.\d*[eE][+-]?\d+|\.\d+[eE][+-]?\d+)$"
)
_ALIAS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

SUPPORTED_EXTENSIONS = {".csv", ".json", ".jsonl", ".ndjson"}


@dataclass(frozen=True)
class ColumnSchema:
    """Inferred schema for a single column."""

    name: str
    sql_type: str  # One of: INTEGER, REAL, TEXT, NULL


@dataclass(frozen=True)
class TableSchema:
    """Schema metadata for a loaded SQLite table."""

    alias: str
    source_path: Path
    columns: tuple[ColumnSchema, ...]
    row_count: int


def quote_identifier(name: str) -> str:
    """Safely quote a SQLite identifier."""
    return '"' + name.replace('"', '""') + '"'


def derive_alias(path: Path) -> str:
    """Derive a valid SQLite table alias from a file path stem."""
    raw = re.sub(r"[^A-Za-z0-9_]", "_", path.stem)
    if not raw:
        raw = "table"
    if raw[0].isdigit():
        raw = f"t_{raw}"
    return raw


def validate_alias(alias: str) -> str:
    """Validate an explicit table alias."""
    if not alias or not _ALIAS_RE.match(alias):
        raise ValueError(
            f"Invalid table alias {alias!r}. "
            "Aliases must start with a letter or underscore and contain only letters, digits, or underscores."
        )
    return alias


def parse_table_spec(spec: str) -> tuple[str, Path]:
    """Parse an ALIAS=PATH specification."""
    if "=" not in spec:
        raise ValueError(f"Invalid --table specification {spec!r}; expected ALIAS=PATH.")
    alias_part, path_part = spec.split("=", 1)
    alias = validate_alias(alias_part.strip())
    path_str = path_part.strip()
    if not path_str:
        raise ValueError(f"Missing file path in --table specification {spec!r}.")
    return alias, Path(path_str)


def resolve_inputs(
    files: Sequence[str | Path],
    table_specs: Sequence[str],
) -> list[tuple[str, Path]]:
    """Resolve positional files and --table ALIAS=PATH specs into unique (alias, path) pairs."""
    resolved: list[tuple[str, Path]] = []
    seen_aliases: set[str] = set()

    for spec in table_specs:
        alias, path = parse_table_spec(spec)
        if alias in seen_aliases:
            raise ValueError(f"Duplicate table alias: {alias!r}")
        seen_aliases.add(alias)
        resolved.append((alias, path))

    for file_item in files:
        path = Path(file_item)
        alias = derive_alias(path)
        if alias in seen_aliases:
            raise ValueError(
                f"Duplicate table alias {alias!r} derived from {str(path)!r}. "
                "Use --table ALIAS=PATH to assign a unique alias."
            )
        seen_aliases.add(alias)
        resolved.append((alias, path))

    if not resolved:
        raise ValueError("No input files provided. Pass file paths or --table ALIAS=PATH.")

    return resolved


def _infer_csv_cell_type(value: str | None) -> str:
    if value is None or value == "":
        return "NULL"
    stripped = value.strip()
    if stripped == "":
        return "TEXT"
    if _INT_RE.match(stripped):
        return "INTEGER"
    if _FLOAT_RE.match(stripped):
        try:
            num = float(stripped)
            if math.isfinite(num):
                return "REAL"
        except ValueError:
            pass
    return "TEXT"


def _infer_json_cell_type(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "INTEGER"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, float):
        return "REAL" if math.isfinite(value) else "TEXT"
    return "TEXT"


def _promote_type(current: str, incoming: str) -> str:
    if current == "NULL":
        return incoming
    if incoming == "NULL":
        return current
    if current == incoming:
        return current
    if {current, incoming} == {"INTEGER", "REAL"}:
        return "REAL"
    return "TEXT"


def _coerce_csv_value(value: str | None, target_type: str) -> Any:
    if value is None or value == "":
        return None
    if target_type == "INTEGER":
        return int(value.strip())
    if target_type == "REAL":
        return float(value.strip())
    return value


def _coerce_json_value(value: Any, target_type: str) -> Any:
    if value is None:
        return None
    if target_type == "INTEGER":
        if isinstance(value, bool):
            return int(value)
        return int(value)
    if target_type == "REAL":
        if isinstance(value, bool):
            return float(int(value))
        return float(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value) if not isinstance(value, str) else value


def _read_csv_records(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV file {str(path)!r} is empty or missing a header row.")
        columns = list(reader.fieldnames)
        if any(col == "" for col in columns):
            raise ValueError(f"CSV file {str(path)!r} contains an empty column header.")
        if len(set(columns)) != len(columns):
            raise ValueError(f"CSV file {str(path)!r} contains duplicate column headers.")

        rows: list[dict[str, Any]] = []
        for idx, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(
                    f"CSV file {str(path)!r} line {idx} has more fields than header columns."
                )
            rows.append(dict(row))
        return columns, rows


def _collect_json_columns(records: Iterable[dict[str, Any]]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for record in records:
        for key in record.keys():
            key_str = str(key)
            if key_str not in seen:
                seen.add(key_str)
                columns.append(key_str)
    return columns


def _read_json_records(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    with path.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)

    if isinstance(data, dict):
        records = [data]
    elif isinstance(data, list):
        if not data:
            raise ValueError(f"JSON file {str(path)!r} contains no records.")
        if not all(isinstance(item, dict) for item in data):
            raise ValueError(f"JSON file {str(path)!r} must contain a list of JSON objects.")
        records = data
    else:
        raise ValueError(f"JSON file {str(path)!r} must contain a JSON object or array of objects.")

    columns = _collect_json_columns(records)
    if not columns:
        raise ValueError(f"JSON file {str(path)!r} contains objects with no keys.")
    return columns, records


def _read_jsonl_records(path: Path) -> tuple[list[str], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_num, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON on line {line_num} of {str(path)!r}: {exc.msg}"
                ) from exc
            if not isinstance(item, dict):
                raise ValueError(
                    f"Line {line_num} of {str(path)!r} must be a JSON object."
                )
            records.append(item)

    if not records:
        raise ValueError(f"JSONL file {str(path)!r} contains no records.")

    columns = _collect_json_columns(records)
    if not columns:
        raise ValueError(f"JSONL file {str(path)!r} contains objects with no keys.")
    return columns, records


def load_file_into_sqlite(
    conn: sqlite3.Connection,
    alias: str,
    path: Path,
) -> TableSchema:
    """Load a CSV, JSON, or JSONL/NDJSON file into an in-memory SQLite table."""
    validate_alias(alias)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {str(path)!r}")
    if not path.is_file():
        raise ValueError(f"Input path is not a file: {str(path)!r}")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension {ext!r} for {str(path)!r}. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    is_csv = ext == ".csv"
    if is_csv:
        columns, records = _read_csv_records(path)
        infer_cell = _infer_csv_cell_type
        coerce_cell = _coerce_csv_value
    elif ext == ".json":
        columns, records = _read_json_records(path)
        infer_cell = _infer_json_cell_type
        coerce_cell = _coerce_json_value
    else:
        columns, records = _read_jsonl_records(path)
        infer_cell = _infer_json_cell_type
        coerce_cell = _coerce_json_value

    inferred_types: dict[str, str] = {col: "NULL" for col in columns}
    for record in records:
        for col in columns:
            cell_type = infer_cell(record.get(col))
            inferred_types[col] = _promote_type(inferred_types[col], cell_type)

    col_schemas = tuple(
        ColumnSchema(name=col, sql_type=inferred_types[col]) for col in columns
    )

    col_defs = ", ".join(
        f"{quote_identifier(col.name)} {'TEXT' if col.sql_type == 'NULL' else col.sql_type}"
        for col in col_schemas
    )
    quoted_table = quote_identifier(alias)
    conn.execute(f"CREATE TABLE {quoted_table} ({col_defs});")

    if records:
        placeholders = ", ".join("?" for _ in columns)
        col_list = ", ".join(quote_identifier(col) for col in columns)
        insert_sql = f"INSERT INTO {quoted_table} ({col_list}) VALUES ({placeholders});"
        values = [
            tuple(coerce_cell(record.get(col), inferred_types[col]) for col in columns)
            for record in records
        ]
        conn.executemany(insert_sql, values)

    conn.commit()
    return TableSchema(
        alias=alias,
        source_path=path,
        columns=col_schemas,
        row_count=len(records),
    )


def load_tables(
    conn: sqlite3.Connection,
    sources: Sequence[tuple[str, Path]],
) -> list[TableSchema]:
    """Load multiple (alias, path) sources into SQLite and return their schemas."""
    return [load_file_into_sqlite(conn, alias, path) for alias, path in sources]
