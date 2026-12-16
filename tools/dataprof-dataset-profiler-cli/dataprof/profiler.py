"""Core dataset profiling logic."""

from __future__ import annotations

from collections import Counter
import json
import math
import re
import statistics
from typing import Any

_INT_RE = re.compile(r"^[+-]?\d+$")


def _is_null(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def _classify_value(value: Any) -> tuple[str, Any, float | None]:
    """Classify a non-null value into (type_name, hashable_key, numeric_value)."""
    if isinstance(value, bool):
        return "bool", value, None
    if isinstance(value, int):
        return "int", value, float(value)
    if isinstance(value, float):
        if math.isfinite(value):
            return "float", value, value
        return "float", str(value), None
    if isinstance(value, (list, dict)):
        serialized = json.dumps(value, sort_keys=True)
        return "json", serialized, None

    text = str(value).strip()
    lowered = text.lower()
    if lowered in {"true", "false"}:
        return "bool", lowered == "true", None
    if _INT_RE.match(text):
        parsed_int = int(text)
        return "int", parsed_int, float(parsed_int)
    try:
        parsed_float = float(text)
        if math.isfinite(parsed_float):
            return "float", parsed_float, parsed_float
    except ValueError:
        pass

    return "string", str(value), None


def _resolve_column_type(observed_types: set[str]) -> tuple[str, bool]:
    """Return (inferred_type, is_mixed_types)."""
    if not observed_types:
        return "null", False
    if len(observed_types) == 1:
        return next(iter(observed_types)), False
    if observed_types == {"int", "float"}:
        return "float", False
    return "mixed", True


def profile_column(name: str, values: list[Any], top_k: int = 5) -> dict[str, Any]:
    """Compute profile metrics and data-quality flags for a single column."""
    row_count = len(values)
    null_count = 0
    observed_types: set[str] = set()
    numeric_values: list[float] = []
    value_counts: Counter[Any] = Counter()

    for raw in values:
        if _is_null(raw):
            null_count += 1
            continue
        val_type, key, num_val = _classify_value(raw)
        observed_types.add(val_type)
        value_counts[key] += 1
        if num_val is not None:
            numeric_values.append(num_val)

    non_null_count = row_count - null_count
    null_rate = (null_count / row_count) if row_count > 0 else 0.0
    cardinality = len(value_counts)

    inferred_type, mixed_types = _resolve_column_type(observed_types)
    constant_column = non_null_count > 0 and cardinality == 1
    all_null = row_count > 0 and non_null_count == 0

    quality_flags: list[str] = []
    if mixed_types:
        quality_flags.append("mixed_types")
    if constant_column:
        quality_flags.append("constant_column")
    if all_null:
        quality_flags.append("all_null")

    numeric_stats: dict[str, float | None] | None = None
    if inferred_type in {"int", "float"} and numeric_values:
        numeric_stats = {
            "min": min(numeric_values),
            "max": max(numeric_values),
            "mean": statistics.mean(numeric_values),
            "median": statistics.median(numeric_values),
            "stddev": statistics.stdev(numeric_values) if len(numeric_values) >= 2 else 0.0,
        }

    top_items = sorted(
        value_counts.items(),
        key=lambda item: (-item[1], str(item[0])),
    )[: max(0, top_k)]
    top_values = [{"value": val, "count": cnt} for val, cnt in top_items]

    return {
        "name": name,
        "inferred_type": inferred_type,
        "observed_types": sorted(observed_types),
        "row_count": row_count,
        "null_count": null_count,
        "null_rate": round(null_rate, 6),
        "non_null_count": non_null_count,
        "cardinality": cardinality,
        "numeric_stats": numeric_stats,
        "top_values": top_values,
        "quality_flags": quality_flags,
    }


def profile_dataset(
    columns: list[str],
    rows: list[dict[str, Any]],
    top_k: int = 5,
    source: str = "<input>",
    fmt: str = "unknown",
) -> dict[str, Any]:
    """Profile all columns in a dataset and return a structured report dictionary."""
    if not columns and rows:
        seen: set[str] = set()
        for row in rows:
            for k in row.keys():
                ks = str(k)
                if ks not in seen:
                    seen.add(ks)
                    columns.append(ks)

    column_profiles: list[dict[str, Any]] = []
    for col in columns:
        col_values = [row.get(col) for row in rows]
        column_profiles.append(profile_column(col, col_values, top_k=top_k))

    flagged_columns = [c["name"] for c in column_profiles if c["quality_flags"]]

    return {
        "source": source,
        "format": fmt,
        "row_count": len(rows),
        "column_count": len(columns),
        "top_k": top_k,
        "flagged_column_count": len(flagged_columns),
        "columns": column_profiles,
    }
