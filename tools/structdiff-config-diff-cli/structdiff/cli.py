"""Command-line interface for structdiff."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from structdiff import __version__
from structdiff.differ import diff_structures
from structdiff.formatters import format_diff
from structdiff.parsers import SUPPORTED_FORMATS, ParseError, parse_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="structdiff",
        description="Semantic diff of JSON, TOML, INI, and CSV files by key/row path.",
    )
    parser.add_argument("left", help="Path to the original (left) file")
    parser.add_argument("right", help="Path to the modified (right) file")
    parser.add_argument(
        "--ignore-path",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Key/row path or glob pattern to ignore (repeatable)",
    )
    parser.add_argument(
        "--ignore-order",
        action="store_true",
        help="Compare lists and CSV rows without regard to order",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--input-format",
        choices=("auto", *SUPPORTED_FORMATS),
        default="auto",
        help="Input file format override (default: auto-detect by extension)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with status 1 if any differences are found",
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

    try:
        left_data = parse_file(args.left, input_format=args.input_format)
        right_data = parse_file(args.right, input_format=args.input_format)
    except (OSError, ParseError) as exc:
        print(f"structdiff error: {exc}", file=sys.stderr)
        return 2

    result = diff_structures(
        left_data,
        right_data,
        left=args.left,
        right=args.right,
        ignore_paths=args.ignore_path,
        ignore_order=args.ignore_order,
    )
    print(format_diff(result, output_format=args.format))

    if args.strict and result.has_differences:
        return 1
    return 0
