"""Zero-dependency CSV and JSONL numeric series parser."""

from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence, TextIO

_COMMON_LABEL_FIELDS = ("label", "name", "x", "date", "category", "timestamp", "time", "step", "index")


@dataclass(frozen=True)
class Series:
    """A named numeric data series with aligned string labels."""

    name: str
    labels: tuple[str, ...]
    values: tuple[float, ...]

    def __len__(self) -> int:
        return len(self.values)


@dataclass(frozen=True)
class ParsedDataset:
    """Collection of aligned series parsed from a tabular or JSONL source."""

    labels: tuple[str, ...]
    series: tuple[Series, ...]

    @property
    def is_empty(self) -> bool:
        return len(self.series) == 0 or len(self.labels) == 0

    def first_series(self) -> Series | None:
        return self.series[0] if self.series else None


def _to_finite_float(raw: object, context: str) -> float:
    if isinstance(raw, bool):
        raise ValueError(f"Expected numeric value for {context}, got boolean {raw!r}")
    if isinstance(raw, (int, float)):
        val = float(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise ValueError(f"Empty numeric value for {context}")
        try:
            val = float(text)
        except ValueError as exc:
            raise ValueError(f"Invalid numeric value {raw!r} for {context}") from exc
    else:
        raise ValueError(f"Expected numeric value for {context}, got {raw!r}")

    if not math.isfinite(val):
        raise ValueError(f"Non-finite numeric value {val!r} for {context}")
    return val


def _is_numeric_token(raw: object) -> bool:
    if isinstance(raw, bool):
        return False
    if isinstance(raw, (int, float)):
        return math.isfinite(float(raw))
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return False
        try:
            val = float(text)
        except ValueError:
            return False
        return math.isfinite(val)
    return False


def detect_format(text: str, filename: str | Path | None = None) -> str:
    """Detect whether input is 'csv' or 'jsonl'."""
    if filename is not None:
        suffix = Path(filename).suffix.lower()
        if suffix in {".jsonl", ".ndjson", ".json"}:
            return "jsonl"
        if suffix == ".csv":
            return "csv"

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("{") or stripped.startswith("["):
            return "jsonl"
        if _is_numeric_token(stripped):
            # Single-column bare numbers work identically in CSV and JSONL,
            # but JSONL handles bare JSON numbers directly.
            return "jsonl"
        return "csv"
    return "csv"


def _parse_csv(
    text: str,
    label_field: str | None = None,
    value_fields: Sequence[str] | None = None,
) -> ParsedDataset:
    stripped_lines = [line for line in text.splitlines() if line.strip()]
    if not stripped_lines:
        return ParsedDataset(labels=(), series=())

    reader = csv.reader(io.StringIO("\n".join(stripped_lines)))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return ParsedDataset(labels=(), series=())

    first_row = [cell.strip() for cell in rows[0]]
    has_header = not all(_is_numeric_token(cell) for cell in first_row)

    if has_header:
        headers = first_row
        data_rows = rows[1:]
        if not data_rows:
            return ParsedDataset(labels=(), series=())
    else:
        headers = [f"series_{i + 1}" if len(first_row) > 1 else "value" for i in range(len(first_row))]
        data_rows = rows

    # Determine label column index
    label_idx: int | None = None
    if label_field is not None:
        if label_field not in headers:
            raise ValueError(f"Label field {label_field!r} not found in CSV headers: {headers}")
        label_idx = headers.index(label_field)
    elif has_header:
        # Check common label field names first
        lowered = [h.lower() for h in headers]
        for candidate in _COMMON_LABEL_FIELDS:
            if candidate in lowered:
                idx = lowered.index(candidate)
                if value_fields is None or headers[idx] not in value_fields:
                    label_idx = idx
                    break
        # Otherwise pick first non-numeric column in first data row
        if label_idx is None:
            sample = data_rows[0]
            for idx, cell in enumerate(sample):
                if idx < len(headers) and not _is_numeric_token(cell):
                    if value_fields is None or headers[idx] not in value_fields:
                        label_idx = idx
                        break

    # Determine value column indices
    if value_fields is not None:
        val_indices: list[int] = []
        for vf in value_fields:
            if vf not in headers:
                raise ValueError(f"Value field {vf!r} not found in CSV headers: {headers}")
            val_indices.append(headers.index(vf))
    else:
        val_indices = []
        sample = data_rows[0]
        for idx, _header in enumerate(headers):
            if idx == label_idx:
                continue
            if idx < len(sample) and _is_numeric_token(sample[idx]):
                val_indices.append(idx)
        if not val_indices:
            raise ValueError(f"No numeric value columns found in CSV headers: {headers}")

    labels: list[str] = []
    buckets: dict[int, list[float]] = {idx: [] for idx in val_indices}

    for row_num, row in enumerate(data_rows, start=1):
        if label_idx is not None and label_idx < len(row):
            lbl = row[label_idx].strip() or str(row_num)
        else:
            lbl = str(row_num)
        labels.append(lbl)

        for idx in val_indices:
            if idx >= len(row):
                raise ValueError(f"Row {row_num} missing column {headers[idx]!r}")
            buckets[idx].append(_to_finite_float(row[idx], f"column {headers[idx]!r} row {row_num}"))

    lbl_tuple = tuple(labels)
    series_list = tuple(
        Series(name=headers[idx], labels=lbl_tuple, values=tuple(buckets[idx]))
        for idx in val_indices
    )
    return ParsedDataset(labels=lbl_tuple, series=series_list)


def _parse_jsonl(
    text: str,
    label_field: str | None = None,
    value_fields: Sequence[str] | None = None,
) -> ParsedDataset:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ParsedDataset(labels=(), series=())

    records: list[object] = []
    for line_num, line in enumerate(lines, start=1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_num}: {exc}") from exc

    # Handle bare numeric lines: e.g. 10 \n 20 \n 30
    if all(isinstance(rec, (int, float)) and not isinstance(rec, bool) for rec in records):
        labels = tuple(str(i + 1) for i in range(len(records)))
        values = tuple(_to_finite_float(rec, f"line {i + 1}") for i, rec in enumerate(records))
        name = value_fields[0] if value_fields else "value"
        return ParsedDataset(
            labels=labels,
            series=(Series(name=name, labels=labels, values=values),),
        )

    if not all(isinstance(rec, dict) for rec in records):
        raise ValueError("JSONL records must be JSON objects or numbers")

    dict_records: list[dict[str, object]] = records  # type: ignore[assignment]
    first_obj = dict_records[0]

    # Determine label field
    resolved_label: str | None = label_field
    if resolved_label is None:
        lower_map = {k.lower(): k for k in first_obj.keys()}
        for candidate in _COMMON_LABEL_FIELDS:
            if candidate in lower_map:
                orig = lower_map[candidate]
                if value_fields is None or orig not in value_fields:
                    resolved_label = orig
                    break

    # Determine value fields
    if value_fields is not None:
        resolved_values = list(value_fields)
    else:
        resolved_values = [
            k
            for k, v in first_obj.items()
            if k != resolved_label and _is_numeric_token(v)
        ]
        if not resolved_values:
            raise ValueError("No numeric value fields found in JSONL records")

    labels_list: list[str] = []
    buckets: dict[str, list[float]] = {vf: [] for vf in resolved_values}

    for idx, obj in enumerate(dict_records, start=1):
        if resolved_label is not None and resolved_label in obj and obj[resolved_label] is not None:
            lbl = str(obj[resolved_label]).strip() or str(idx)
        else:
            lbl = str(idx)
        labels_list.append(lbl)

        for vf in resolved_values:
            if vf not in obj:
                raise ValueError(f"Record {idx} missing value field {vf!r}")
            buckets[vf].append(_to_finite_float(obj[vf], f"field {vf!r} record {idx}"))

    lbl_tuple = tuple(labels_list)
    series_list = tuple(
        Series(name=vf, labels=lbl_tuple, values=tuple(buckets[vf]))
        for vf in resolved_values
    )
    return ParsedDataset(labels=lbl_tuple, series=series_list)


def parse_text(
    text: str,
    fmt: str = "auto",
    label_field: str | None = None,
    value_fields: Sequence[str] | None = None,
    filename: str | Path | None = None,
) -> ParsedDataset:
    """Parse CSV or JSONL text into a ParsedDataset."""
    chosen = detect_format(text, filename=filename) if fmt == "auto" else fmt.lower()
    if chosen == "csv":
        return _parse_csv(text, label_field=label_field, value_fields=value_fields)
    if chosen == "jsonl":
        return _parse_jsonl(text, label_field=label_field, value_fields=value_fields)
    raise ValueError(f"Unsupported format {fmt!r}; expected 'auto', 'csv', or 'jsonl'")


def parse_file(
    path: str | Path,
    fmt: str = "auto",
    label_field: str | None = None,
    value_fields: Sequence[str] | None = None,
) -> ParsedDataset:
    """Read and parse a CSV or JSONL file from disk."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    return parse_text(
        text,
        fmt=fmt,
        label_field=label_field,
        value_fields=value_fields,
        filename=p,
    )


def parse_data(
    source: str | Path | TextIO | None,
    fmt: str = "auto",
    label_field: str | None = None,
    value_fields: Sequence[str] | None = None,
    stdin: TextIO | None = None,
) -> ParsedDataset:
    """Parse data from a file path, '-' / None (stdin), or an open TextIO stream."""
    if source is None or source == "-":
        if stdin is None:
            import sys

            stdin = sys.stdin
        return parse_text(
            stdin.read(),
            fmt=fmt,
            label_field=label_field,
            value_fields=value_fields,
        )
    if hasattr(source, "read"):
        return parse_text(
            source.read(),  # type: ignore[union-attr]
            fmt=fmt,
            label_field=label_field,
            value_fields=value_fields,
        )
    return parse_file(
        source,
        fmt=fmt,
        label_field=label_field,
        value_fields=value_fields,
    )
