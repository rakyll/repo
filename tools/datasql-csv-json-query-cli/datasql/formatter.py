"""Output formatters for DataSQL query results."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from datasql.query import QueryResult

SUPPORTED_FORMATS = ("csv", "json", "jsonl", "table")


def _row_to_dict(columns: list[str], row: tuple[Any, ...]) -> dict[str, Any]:
    return dict(zip(columns, row))


def format_csv(result: QueryResult) -> str:
    """Format query results as RFC 4180 CSV with LF line endings."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(result.columns)
    for row in result.rows:
        writer.writerow(["" if val is None else val for val in row])
    return buf.getvalue()


def format_json(result: QueryResult) -> str:
    """Format query results as a pretty-printed JSON array of objects."""
    records = [_row_to_dict(result.columns, row) for row in result.rows]
    return json.dumps(records, indent=2, ensure_ascii=False) + "\n"


def format_jsonl(result: QueryResult) -> str:
    """Format query results as newline-delimited JSON objects."""
    if not result.rows:
        return ""
    lines = [
        json.dumps(_row_to_dict(result.columns, row), ensure_ascii=False)
        for row in result.rows
    ]
    return "\n".join(lines) + "\n"


def format_table(result: QueryResult) -> str:
    """Format query results as an aligned ASCII table."""
    if not result.columns:
        return ""

    str_rows = [
        ["NULL" if val is None else str(val) for val in row]
        for row in result.rows
    ]
    widths = [len(col) for col in result.columns]
    for row in str_rows:
        for idx, cell in enumerate(row):
            if len(cell) > widths[idx]:
                widths[idx] = len(cell)

    header = " | ".join(col.ljust(widths[idx]) for idx, col in enumerate(result.columns))
    separator = "-+-".join("-" * widths[idx] for idx in range(len(result.columns)))
    lines = [header, separator]
    for row in str_rows:
        lines.append(" | ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(row)))
    return "\n".join(lines) + "\n"


def format_result(result: QueryResult, output_format: str) -> str:
    """Format a QueryResult using the requested output format."""
    fmt = output_format.lower()
    if fmt == "csv":
        return format_csv(result)
    if fmt == "json":
        return format_json(result)
    if fmt == "jsonl":
        return format_jsonl(result)
    if fmt == "table":
        return format_table(result)
    raise ValueError(
        f"Unsupported output format {output_format!r}. "
        f"Supported formats: {', '.join(SUPPORTED_FORMATS)}"
    )
