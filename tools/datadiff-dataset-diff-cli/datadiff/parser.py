"""Dataset parsers for CSV and JSONL files using Python's standard library."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class DataFormatError(Exception):
    """Raised when a dataset cannot be read or parsed."""


@dataclass
class Dataset:
    """In-memory representation of a tabular dataset."""

    columns: list[str]
    rows: list[dict[str, Any]]
    source_format: str


def detect_format(path: Path, explicit_format: str | None = None) -> str:
    """Determine dataset format ('csv' or 'jsonl') from override or file extension."""
    if explicit_format is not None:
        fmt = explicit_format.lower().strip()
        if fmt == "ndjson":
            return "jsonl"
        if fmt in ("csv", "jsonl"):
            return fmt
        raise DataFormatError(f"Unsupported format '{explicit_format}'. Expected 'csv' or 'jsonl'.")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return "csv"
    if suffix in (".jsonl", ".ndjson"):
        return "jsonl"
    raise DataFormatError(
        f"Cannot infer format from extension '{suffix or '<none>'}' for '{path}'. "
        "Use .csv/.jsonl or specify format explicitly."
    )


def _load_csv(path: Path) -> Dataset:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                return Dataset(columns=[], rows=[], source_format="csv")
            columns = list(reader.fieldnames)
            if len(set(columns)) != len(columns):
                raise DataFormatError(f"Duplicate column names in CSV header of '{path}'.")
            rows: list[dict[str, Any]] = []
            for idx, row in enumerate(reader, start=2):
                if None in row:
                    raise DataFormatError(
                        f"Malformed CSV row {idx} in '{path}': more fields than header columns."
                    )
                rows.append(dict(row))
            return Dataset(columns=columns, rows=rows, source_format="csv")
    except UnicodeDecodeError as exc:
        raise DataFormatError(f"Failed to decode '{path}' as UTF-8: {exc}") from exc
    except csv.Error as exc:
        raise DataFormatError(f"CSV parse error in '{path}': {exc}") from exc
    except OSError as exc:
        raise DataFormatError(f"Unable to read '{path}': {exc}") from exc


def _load_jsonl(path: Path) -> Dataset:
    columns: list[str] = []
    seen_cols: set[str] = set()
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig") as fh:
            for line_no, raw_line in enumerate(fh, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise DataFormatError(
                        f"Invalid JSON on line {line_no} of '{path}': {exc}"
                    ) from exc
                if not isinstance(obj, dict):
                    raise DataFormatError(
                        f"Expected JSON object on line {line_no} of '{path}', got {type(obj).__name__}."
                    )
                for key in obj.keys():
                    if key not in seen_cols:
                        seen_cols.add(key)
                        columns.append(key)
                rows.append(obj)
        return Dataset(columns=columns, rows=rows, source_format="jsonl")
    except UnicodeDecodeError as exc:
        raise DataFormatError(f"Failed to decode '{path}' as UTF-8: {exc}") from exc
    except OSError as exc:
        raise DataFormatError(f"Unable to read '{path}': {exc}") from exc


def load_dataset(path: str | Path, fmt: str | None = None) -> Dataset:
    """Load a CSV or JSONL dataset from disk."""
    p = Path(path)
    if not p.exists():
        raise DataFormatError(f"File not found: '{p}'.")
    if not p.is_file():
        raise DataFormatError(f"Path is not a regular file: '{p}'.")

    resolved_fmt = detect_format(p, explicit_format=fmt)
    if resolved_fmt == "csv":
        return _load_csv(p)
    return _load_jsonl(p)
