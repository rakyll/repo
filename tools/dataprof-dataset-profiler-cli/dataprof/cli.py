"""Command-line interface for DataProf."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from dataprof import __version__
from dataprof.formatter import format_report
from dataprof.loader import DataLoadError, load_dataset
from dataprof.profiler import profile_dataset


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataprof",
        description="Profile CSV, JSON, and JSONL datasets for schema, stats, and data-quality flags.",
    )
    parser.add_argument(
        "input",
        help="Path to input dataset file (.csv, .tsv, .json, .jsonl), or '-' for stdin.",
    )
    parser.add_argument(
        "-f",
        "--format",
        dest="input_format",
        choices=["auto", "csv", "json", "jsonl"],
        default="auto",
        help="Input dataset format (default: auto).",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_format",
        choices=["table", "json", "markdown", "md"],
        default="table",
        help="Output report format (default: table).",
    )
    parser.add_argument(
        "-k",
        "--top-k",
        type=int,
        default=5,
        help="Number of top frequent values to report per column (default: 5).",
    )
    parser.add_argument(
        "-d",
        "--delimiter",
        default=None,
        help="CSV field delimiter (default: ',' for .csv or '\\t' for .tsv).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.top_k < 0:
        print("Error: --top-k must be >= 0.", file=sys.stderr)
        return 2

    try:
        columns, rows, resolved_fmt = load_dataset(
            source=args.input,
            fmt=args.input_format,
            delimiter=args.delimiter,
            stdin_stream=sys.stdin if args.input == "-" else None,
        )
    except DataLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    report = profile_dataset(
        columns=columns,
        rows=rows,
        top_k=args.top_k,
        source="<stdin>" if args.input == "-" else args.input,
        fmt=resolved_fmt,
    )
    print(format_report(report, output_format=args.output_format))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
