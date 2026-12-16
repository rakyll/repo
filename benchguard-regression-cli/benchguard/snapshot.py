"""JSON and termchart-compatible flat JSONL snapshot I/O."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .runner import BenchmarkResult


def snapshot_to_dict(result: BenchmarkResult) -> dict[str, Any]:
    """Convert a BenchmarkResult into a flat dict with string and numeric fields."""
    return {
        "label": result.label,
        "timestamp": result.timestamp,
        "target": result.target,
        "warmup": result.warmup,
        "iterations": result.iterations,
        "median_ms": result.median_ms,
        "p95_ms": result.p95_ms,
        "peak_kb": result.peak_kb,
        "min_ms": result.min_ms,
        "max_ms": result.max_ms,
    }


def format_json(result: BenchmarkResult, indent: int = 2) -> str:
    """Serialize a BenchmarkResult as pretty-printed JSON."""
    return json.dumps(snapshot_to_dict(result), indent=indent)


def format_jsonl(result: BenchmarkResult) -> str:
    """Serialize a BenchmarkResult as a single flat JSONL line compatible with termchart."""
    return json.dumps(snapshot_to_dict(result), separators=(",", ":"))


def save_snapshot(
    result: BenchmarkResult,
    path: str | Path,
    fmt: str | None = None,
    append: bool = False,
) -> Path:
    """Save a BenchmarkResult to a JSON or JSONL file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    resolved_fmt = fmt
    if resolved_fmt is None:
        resolved_fmt = "jsonl" if out_path.suffix.lower() == ".jsonl" else "json"

    if resolved_fmt == "jsonl":
        mode = "a" if append else "w"
        with out_path.open(mode, encoding="utf-8") as fh:
            fh.write(format_jsonl(result) + "\n")
    elif resolved_fmt == "json":
        with out_path.open("w", encoding="utf-8") as fh:
            fh.write(format_json(result) + "\n")
    else:
        raise ValueError(f"Unsupported snapshot format: {resolved_fmt}")

    return out_path


def load_snapshot(path: str | Path, label: str | None = None) -> dict[str, Any]:
    """Load a snapshot dict from a JSON or JSONL file.

    For JSONL files (or JSON arrays), returns the last record matching ``label``
    if given, or the last record in the file.
    """
    in_path = Path(path)
    raw = in_path.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"Snapshot file is empty: {in_path}")

    records: list[dict[str, Any]] = []
    if in_path.suffix.lower() == ".jsonl":
        for line_no, line in enumerate(raw.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict):
                raise ValueError(
                    f"Expected JSON object on line {line_no} of {in_path}"
                )
            records.append(obj)
    else:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            # Fallback: treat as JSONL even without .jsonl extension
            for line_no, line in enumerate(raw.splitlines(), start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                if not isinstance(obj, dict):
                    raise ValueError(
                        f"Expected JSON object on line {line_no} of {in_path}"
                    )
                records.append(obj)
        else:
            if isinstance(parsed, dict):
                records.append(parsed)
            elif isinstance(parsed, list):
                for item in parsed:
                    if not isinstance(item, dict):
                        raise ValueError(f"Expected JSON objects in list in {in_path}")
                    records.append(item)
            else:
                raise ValueError(f"Expected JSON object or list in {in_path}")

    if not records:
        raise ValueError(f"No snapshot records found in {in_path}")

    if label is not None:
        matching = [r for r in records if r.get("label") == label]
        if not matching:
            raise ValueError(f"No snapshot with label '{label}' found in {in_path}")
        return matching[-1]

    return records[-1]
