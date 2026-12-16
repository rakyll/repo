"""Dataset loading utilities for CSV, JSON, and JSONL inputs."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, TextIO


class DataLoadError(ValueError):
    """Raised when an input dataset cannot be parsed or has an invalid structure."""


def detect_format(source: str, content_sample: str | None = None) -> str:
    """Detect dataset format ('csv', 'json', or 'jsonl') from filename or content."""
    if source != "-":
        suffix = Path(source).suffix.lower()
        if suffix in {".csv", ".tsv"}:
            return "csv"
        if suffix == ".json":
            return "json"
        if suffix in {".jsonl", ".ndjson"}:
            return "jsonl"

    if content_sample is not None:
        stripped = content_sample.lstrip()
        if stripped.startswith("["):
            return "json"
        if stripped.startswith("{"):
            return "jsonl"

    return "csv"


def _collect_columns(rows: list[dict[str, Any]]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            key_str = str(key)
            if key_str not in seen:
                seen.add(key_str)
                columns.append(key_str)
    return columns


def _load_csv(stream: TextIO, delimiter: str) -> tuple[list[str], list[dict[str, Any]]]:
    reader = csv.DictReader(stream, delimiter=delimiter)
    if reader.fieldnames is None:
        return [], []
    columns = [str(col) for col in reader.fieldnames]
    rows: list[dict[str, Any]] = []
    for raw_row in reader:
        row: dict[str, Any] = {}
        for col in columns:
            row[col] = raw_row.get(col)
        rows.append(row)
    return columns, rows


def _load_json(stream: TextIO) -> tuple[list[str], list[dict[str, Any]]]:
    text = stream.read().strip()
    if not text:
        return [], []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DataLoadError(f"Invalid JSON input: {exc}") from exc

    if not isinstance(data, list):
        raise DataLoadError("JSON dataset must be a top-level array of objects.")

    rows: list[dict[str, Any]] = []
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            raise DataLoadError(f"JSON array element at index {idx} is not an object.")
        rows.append({str(k): v for k, v in item.items()})

    return _collect_columns(rows), rows


def _load_jsonl(stream: TextIO) -> tuple[list[str], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    for line_no, raw_line in enumerate(stream, start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DataLoadError(f"Invalid JSONL on line {line_no}: {exc}") from exc
        if not isinstance(item, dict):
            raise DataLoadError(f"JSONL line {line_no} is not a JSON object.")
        rows.append({str(k): v for k, v in item.items()})

    return _collect_columns(rows), rows


def load_dataset(
    source: str,
    fmt: str = "auto",
    delimiter: str | None = None,
    stdin_stream: TextIO | None = None,
) -> tuple[list[str], list[dict[str, Any]], str]:
    """Load a dataset from a file path or '-' (stdin).

    Returns (columns, rows, resolved_format).
    """
    valid_formats = {"auto", "csv", "json", "jsonl"}
    if fmt not in valid_formats:
        raise DataLoadError(f"Unsupported format '{fmt}'. Choose from: auto, csv, json, jsonl.")

    if source == "-":
        if stdin_stream is None:
            raise DataLoadError("No stdin stream provided.")
        text = stdin_stream.read()
        resolved_fmt = detect_format(source, text) if fmt == "auto" else fmt
        stream: TextIO = io.StringIO(text)
        effective_delim = delimiter if delimiter is not None else ","
        if resolved_fmt == "csv":
            cols, rows = _load_csv(stream, effective_delim)
        elif resolved_fmt == "json":
            cols, rows = _load_json(stream)
        else:
            cols, rows = _load_jsonl(stream)
        return cols, rows, resolved_fmt

    path = Path(source)
    if not path.exists():
        raise DataLoadError(f"Input file not found: {source}")
    if path.is_dir():
        raise DataLoadError(f"Input path is a directory, expected a file: {source}")

    resolved_fmt = fmt
    if resolved_fmt == "auto":
        with path.open("r", encoding="utf-8", newline="") as f:
            sample = f.read(4096)
        resolved_fmt = detect_format(source, sample)

    effective_delim = delimiter
    if effective_delim is None:
        effective_delim = "\t" if path.suffix.lower() == ".tsv" else ","

    with path.open("r", encoding="utf-8", newline="") as f:
        if resolved_fmt == "csv":
            cols, rows = _load_csv(f, effective_delim)
        elif resolved_fmt == "json":
            cols, rows = _load_json(f)
        else:
            cols, rows = _load_jsonl(f)

    return cols, rows, resolved_fmt
