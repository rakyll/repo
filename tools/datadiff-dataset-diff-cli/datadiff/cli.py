"""Command-line interface for datadiff."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from datadiff.diff import DiffError, DiffResult, diff_datasets
from datadiff.parser import DataFormatError, load_dataset


def _parse_csv_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    for item in values:
        for part in item.split(","):
            stripped = part.strip()
            if stripped:
                result.append(stripped)
    return result


def format_text(result: DiffResult) -> str:
    """Render a DiffResult as human-readable text."""
    if not result.has_diff:
        return "No differences found."

    lines: list[str] = []

    if result.schema_drift.has_drift:
        lines.append("Schema Drift:")
        if result.schema_drift.added_columns:
            lines.append(
                f"  + Added columns: {', '.join(result.schema_drift.added_columns)}"
            )
        if result.schema_drift.removed_columns:
            lines.append(
                f"  - Removed columns: {', '.join(result.schema_drift.removed_columns)}"
            )

    if result.added_rows:
        lines.append(f"Added Rows ({len(result.added_rows)}):")
        for row in result.added_rows:
            lines.append(f"  + {json.dumps(row, sort_keys=False)}")

    if result.removed_rows:
        lines.append(f"Removed Rows ({len(result.removed_rows)}):")
        for row in result.removed_rows:
            lines.append(f"  - {json.dumps(row, sort_keys=False)}")

    if result.changed_rows:
        lines.append(f"Changed Rows ({len(result.changed_rows)}):")
        for row_change in result.changed_rows:
            key_str = ", ".join(f"{k}={v!r}" for k, v in row_change.key.items())
            lines.append(f"  ~ [{key_str}]")
            for fc in row_change.changes:
                lines.append(f"      {fc.column}: {fc.left!r} -> {fc.right!r}")

    return "\n".join(lines)


def format_json(result: DiffResult) -> str:
    """Render a DiffResult as formatted JSON."""
    return json.dumps(result.to_dict(), indent=2)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datadiff",
        description="Diff two CSV or JSONL datasets by key column(s).",
    )
    parser.add_argument("left", help="Path to left (baseline) CSV or JSONL file.")
    parser.add_argument("right", help="Path to right (target) CSV or JSONL file.")
    parser.add_argument(
        "--key",
        action="append",
        required=True,
        help="Key column(s) to match rows (comma-separated or repeatable).",
    )
    parser.add_argument(
        "--ignore-cols",
        action="append",
        default=[],
        help="Column(s) to ignore during schema and row comparison (comma-separated or repeatable).",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=None,
        help="Numeric tolerance for floating-point/numeric field comparisons (must be >= 0).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--left-format",
        choices=("csv", "jsonl"),
        default=None,
        help="Override format detection for left file.",
    )
    parser.add_argument(
        "--right-format",
        choices=("csv", "jsonl"),
        default=None,
        help="Override format detection for right file.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="datadiff 0.1.0",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the datadiff CLI and return exit code (0=no diff, 1=diff, 2=error)."""
    parser = build_parser()
    args = parser.parse_args(argv)

    keys = _parse_csv_list(args.key)
    ignore_cols = _parse_csv_list(args.ignore_cols)

    try:
        left_ds = load_dataset(args.left, fmt=args.left_format)
        right_ds = load_dataset(args.right, fmt=args.right_format)
        result = diff_datasets(
            left_ds,
            right_ds,
            keys=keys,
            ignore_cols=ignore_cols,
            tolerance=args.tolerance,
        )
    except (DataFormatError, DiffError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(format_json(result))
    else:
        print(format_text(result))

    return 1 if result.has_diff else 0
