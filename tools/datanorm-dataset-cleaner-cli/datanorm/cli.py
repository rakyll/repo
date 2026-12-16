"""Command-line interface for DataNorm."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from datanorm.cleaner import (
    DEFAULT_NULL_TOKENS,
    SUPPORTED_FORMATS,
    CleanConfig,
    clean_dataset,
    format_summary,
)


def _parse_csv_list(values: Sequence[str] | None) -> list[str] | None:
    if not values:
        return None
    items: list[str] = []
    for raw in values:
        for part in raw.split(","):
            stripped = part.strip()
            if stripped:
                items.append(stripped)
    return items


def _parse_null_tokens(values: Sequence[str] | None) -> tuple[str, ...]:
    if not values:
        return DEFAULT_NULL_TOKENS
    tokens: list[str] = []
    for raw in values:
        for part in raw.split(","):
            tokens.append(part.strip())
    return tuple(tokens)


def _parse_renames(values: Sequence[str] | None) -> dict[str, str]:
    renames: dict[str, str] = {}
    if not values:
        return renames
    for item in values:
        if "=" not in item:
            raise ValueError(f"Invalid --rename specification {item!r}; expected OLD=NEW")
        old, new = item.split("=", 1)
        old = old.strip()
        new = new.strip()
        if not old or not new:
            raise ValueError(f"Invalid --rename specification {item!r}; empty column name")
        renames[old] = new
    return renames


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="datanorm",
        description=(
            "Clean, normalize, and convert CSV, TSV, JSON, and JSONL datasets "
            "(stdlib-only Python 3 CLI)."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Input file path, or '-' / omitted for stdin.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="Output file path, or '-' / omitted for stdout.",
    )
    parser.add_argument(
        "-f",
        "--input-format",
        choices=("auto", *SUPPORTED_FORMATS),
        default="auto",
        help="Input format (default: auto).",
    )
    parser.add_argument(
        "-t",
        "--output-format",
        choices=("auto", *SUPPORTED_FORMATS),
        default="auto",
        help="Output format (default: auto, inferred from --output or input format).",
    )
    parser.add_argument(
        "--no-trim",
        action="store_true",
        help="Disable trimming leading/trailing whitespace from headers and string values.",
    )
    parser.add_argument(
        "--no-null-normalize",
        action="store_true",
        help="Disable standardizing null tokens.",
    )
    parser.add_argument(
        "--null-tokens",
        action="append",
        help="Comma-separated tokens to treat as null (overrides default null token set).",
    )
    parser.add_argument(
        "--null-case-sensitive",
        action="store_true",
        help="Match null tokens case-sensitively.",
    )
    parser.add_argument(
        "--null-output",
        default="",
        help="String representation for null values in CSV/TSV output (default: empty string).",
    )
    parser.add_argument(
        "--flatten",
        action="store_true",
        help="Flatten nested JSON objects using --flatten-sep.",
    )
    parser.add_argument(
        "--flatten-sep",
        default=".",
        help="Separator for flattened nested JSON keys (default: '.').",
    )
    parser.add_argument(
        "--rename",
        action="append",
        metavar="OLD=NEW",
        help="Rename a column (repeatable).",
    )
    parser.add_argument(
        "--select",
        action="append",
        metavar="COLS",
        help="Comma-separated list of columns to select and order (repeatable).",
    )
    parser.add_argument(
        "--dedupe",
        action="store_true",
        help="Deduplicate rows deterministically, preserving first occurrence.",
    )
    parser.add_argument(
        "--dedupe-by",
        action="append",
        metavar="COLS",
        help="Comma-separated key columns for deduplication (implies --dedupe).",
    )
    parser.add_argument(
        "--drop-empty-rows",
        action="store_true",
        help="Drop rows where all output columns are null or empty.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact JSON output without indentation.",
    )
    parser.add_argument(
        "--summary",
        choices=("none", "text", "json"),
        default="none",
        help="Emit a cleaning summary in text or json format (default: none).",
    )
    parser.add_argument(
        "--summary-output",
        default="stderr",
        help="Where to write the summary: 'stderr' (default), 'stdout', or a file path.",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    stdin_stream=None,
    stdout_stream=None,
    stderr_stream=None,
) -> int:
    stdin = stdin_stream if stdin_stream is not None else sys.stdin
    stdout = stdout_stream if stdout_stream is not None else sys.stdout
    stderr = stderr_stream if stderr_stream is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        renames = _parse_renames(args.rename)
        select_cols = _parse_csv_list(args.select)
        dedupe_by = _parse_csv_list(args.dedupe_by)
        null_tokens = _parse_null_tokens(args.null_tokens)

        config = CleanConfig(
            input_format=args.input_format,
            output_format=args.output_format,
            trim=not args.no_trim,
            normalize_nulls=not args.no_null_normalize,
            null_tokens=null_tokens,
            null_case_insensitive=not args.null_case_sensitive,
            null_output=args.null_output,
            flatten=args.flatten,
            flatten_sep=args.flatten_sep,
            rename=renames,
            select=select_cols,
            dedupe=args.dedupe or (dedupe_by is not None),
            dedupe_by=dedupe_by,
            drop_empty_rows=args.drop_empty_rows,
            compact=args.compact,
        )

        if args.input == "-":
            raw_text = stdin.read()
            in_path = None
        else:
            in_path = Path(args.input)
            raw_text = in_path.read_text(encoding="utf-8-sig")

        out_path = None if args.output == "-" else Path(args.output)
        output_text, summary = clean_dataset(
            raw_text,
            config,
            input_path=in_path,
            output_path=out_path,
        )

        if out_path is None:
            stdout.write(output_text)
        else:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(output_text, encoding="utf-8")

        if args.summary != "none":
            summary_text = format_summary(summary, fmt=args.summary)
            if args.summary_output == "stderr":
                stderr.write(summary_text)
            elif args.summary_output == "stdout":
                stdout.write(summary_text)
            else:
                sum_path = Path(args.summary_output)
                sum_path.parent.mkdir(parents=True, exist_ok=True)
                sum_path.write_text(summary_text, encoding="utf-8")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        stderr.write(f"datanorm: error: {exc}\n")
        return 1
