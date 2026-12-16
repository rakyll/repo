"""Output formatters for semantic diff results."""

from __future__ import annotations

import json
from typing import Any

from structdiff.differ import DiffResult


def _format_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def format_text(result: DiffResult) -> str:
    """Format a DiffResult as human-readable text."""
    if not result.has_differences:
        return "No differences found."

    lines: list[str] = []
    for entry in result.entries:
        if entry.kind == "added":
            lines.append(f"+ {entry.path} = {_format_value(entry.new_value)}")
        elif entry.kind == "removed":
            lines.append(f"- {entry.path} = {_format_value(entry.old_value)}")
        elif entry.kind == "changed":
            lines.append(
                f"~ {entry.path}: {_format_value(entry.old_value)} -> {_format_value(entry.new_value)}"
            )
    return "\n".join(lines)


def format_json(result: DiffResult) -> str:
    """Format a DiffResult as JSON."""
    payload = {
        "left": result.left,
        "right": result.right,
        "has_differences": result.has_differences,
        "summary": result.summary,
        "differences": [entry.to_dict() for entry in result.entries],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


def format_diff(result: DiffResult, output_format: str = "text") -> str:
    """Format a DiffResult using the requested output format ('text' or 'json')."""
    if output_format == "text":
        return format_text(result)
    if output_format == "json":
        return format_json(result)
    raise ValueError(f"Unsupported output format: {output_format!r}")
