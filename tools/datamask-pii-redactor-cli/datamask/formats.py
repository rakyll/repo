"""Format handlers for JSON, JSONL, and CSV files."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import List, Optional, Tuple

from .masker import MaskStats, Masker

SUPPORTED_FORMATS: Tuple[str, ...] = ("json", "jsonl", "csv")


def detect_format(path: Optional[Path], explicit_format: str = "auto") -> str:
    """Determine the file format from an explicit flag or file extension."""
    fmt = explicit_format.strip().lower()
    if fmt != "auto":
        if fmt not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported format: {explicit_format!r}. Expected one of: auto, {', '.join(SUPPORTED_FORMATS)}"
            )
        return fmt

    if path is None:
        raise ValueError("Cannot auto-detect format for stdin; please specify --format.")

    suffix = path.suffix.lower()
    if suffix == ".json":
        return "json"
    if suffix in (".jsonl", ".ndjson"):
        return "jsonl"
    if suffix == ".csv":
        return "csv"
    raise ValueError(
        f"Cannot auto-detect format for {str(path)!r}; please specify --format ({', '.join(SUPPORTED_FORMATS)})."
    )


def process_text(text: str, fmt: str, masker: Masker) -> Tuple[str, MaskStats]:
    """Process raw text in the specified format and return (masked_text, stats)."""
    stats = MaskStats()

    if fmt == "json":
        if not text.strip():
            return text, stats
        data = json.loads(text)
        stats.records_processed = len(data) if isinstance(data, list) else 1
        masked = masker.mask_json_value(data, stats=stats)
        return json.dumps(masked, indent=2, ensure_ascii=False) + "\n", stats

    if fmt == "jsonl":
        out_lines: List[str] = []
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_no}: {exc}") from exc
            stats.records_processed += 1
            masked_record = masker.mask_json_value(record, stats=stats)
            out_lines.append(json.dumps(masked_record, ensure_ascii=False))
        result = ("\n".join(out_lines) + "\n") if out_lines else ""
        return result, stats

    if fmt == "csv":
        if not text:
            return "", stats
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            return "", stats
        headers = rows[0]
        output_buf = io.StringIO()
        writer = csv.writer(output_buf, lineterminator="\n")
        writer.writerow(headers)
        for row in rows[1:]:
            stats.records_processed += 1
            masked_row = [
                masker.mask_column_cell(
                    headers[idx] if idx < len(headers) else "",
                    cell,
                    stats=stats,
                )
                for idx, cell in enumerate(row)
            ]
            writer.writerow(masked_row)
        return output_buf.getvalue(), stats

    raise ValueError(f"Unsupported format: {fmt!r}")
