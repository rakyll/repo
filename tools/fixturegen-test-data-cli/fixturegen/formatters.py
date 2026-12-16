"""Output formatters for generated fixtures (JSON, JSONL, CSV)."""

from __future__ import annotations

import csv
import io
import json
from typing import Any


def _csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"))
    return value


def format_fixtures(records: list[Any], fmt: str) -> str:
    """Serialize generated fixture records into 'json', 'jsonl', or 'csv'."""
    normalized = fmt.lower()
    if normalized == "json":
        return json.dumps(records, indent=2) + "\n"

    if normalized == "jsonl":
        if not records:
            return ""
        return "\n".join(json.dumps(record) for record in records) + "\n"

    if normalized == "csv":
        if not records:
            return ""

        buf = io.StringIO(newline="")
        if all(isinstance(r, dict) for r in records):
            fieldnames: list[str] = []
            seen: set[str] = set()
            for record in records:
                for key in record.keys():
                    if key not in seen:
                        seen.add(key)
                        fieldnames.append(key)

            writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            for record in records:
                writer.writerow({k: _csv_cell(record.get(k)) for k in fieldnames})
            return buf.getvalue()

        writer_simple = csv.writer(buf, lineterminator="\n")
        writer_simple.writerow(["value"])
        for record in records:
            writer_simple.writerow([_csv_cell(record)])
        return buf.getvalue()

    raise ValueError(f"Unsupported output format: {fmt!r}")
