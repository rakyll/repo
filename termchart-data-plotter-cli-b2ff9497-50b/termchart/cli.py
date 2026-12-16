"""Command-line interface for TermChart."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence, TextIO

from termchart.parser import parse_data
from termchart.renderers import render_bar, render_line, render_sparkline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termchart",
        description="Render CSV/JSONL numeric data into terminal bar charts, Braille line plots, and sparklines.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Input CSV or JSONL file path (default: '-' to read from stdin).",
    )
    parser.add_argument(
        "-m",
        "--mode",
        choices=("bar", "line", "sparkline"),
        default="bar",
        help="Chart rendering mode (default: bar).",
    )
    parser.add_argument(
        "-f",
        "--format",
        dest="fmt",
        choices=("auto", "csv", "jsonl"),
        default="auto",
        help="Input data format (default: auto).",
    )
    parser.add_argument(
        "-l",
        "--label-field",
        default=None,
        help="Column or JSON field name to use for point labels.",
    )
    parser.add_argument(
        "-v",
        "--value-field",
        dest="value_fields",
        action="append",
        default=None,
        help="Numeric column or JSON field name (repeatable or comma-separated for multi-series).",
    )
    parser.add_argument(
        "-w",
        "--width",
        type=int,
        default=None,
        help="Output width in terminal columns (default: 50 for bar, 60 for line, full length for sparkline).",
    )
    parser.add_argument(
        "-H",
        "--height",
        type=int,
        default=12,
        help="Plot height in terminal rows for line mode (default: 12).",
    )
    parser.add_argument(
        "--title",
        default=None,
        help="Optional chart title (bar/line) or prefix label (sparkline).",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="Optional prefix label for sparkline mode.",
    )
    parser.add_argument(
        "--legend",
        default=None,
        help="Optional legend text.",
    )
    parser.add_argument(
        "--no-values",
        action="store_true",
        help="Omit numeric value labels at the end of bars in bar mode.",
    )
    return parser


def _expand_value_fields(raw_fields: list[str] | None) -> list[str] | None:
    if not raw_fields:
        return None
    expanded: list[str] = []
    for item in raw_fields:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                expanded.append(cleaned)
    return expanded or None


def main(
    argv: Sequence[str] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    value_fields = _expand_value_fields(args.value_fields)

    try:
        dataset = parse_data(
            args.input,
            fmt=args.fmt,
            label_field=args.label_field,
            value_fields=value_fields,
            stdin=in_stream,
        )

        if args.mode == "bar":
            width = args.width if args.width is not None else 50
            first = dataset.first_series()
            values = first.values if first is not None else ()
            labels = first.labels if first is not None else ()
            rendered = render_bar(
                values,
                labels=labels,
                width=width,
                title=args.title,
                legend=args.legend,
                show_values=not args.no_values,
            )
        elif args.mode == "line":
            width = args.width if args.width is not None else 60
            rendered = render_line(
                dataset.series,
                labels=dataset.labels,
                width=width,
                height=args.height,
                title=args.title,
                legend=args.legend,
            )
        else:  # sparkline
            first = dataset.first_series()
            values = first.values if first is not None else ()
            lbl = args.label if args.label is not None else args.title
            rendered = render_sparkline(
                values,
                width=args.width,
                label=lbl,
                legend=args.legend,
            )

        out_stream.write(rendered + "\n")
        return 0
    except (FileNotFoundError, OSError, ValueError) as exc:
        err_stream.write(f"termchart error: {exc}\n")
        return 1
