"""Command-line interface for TypeCov."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from typecov import __version__
from typecov.analyzer import analyze_paths
from typecov.formatter import format_json, format_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="typecov",
        description="Audit Python files and packages for type-annotation coverage, Any usage, and type:ignore comments.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Python files or directories to audit (default: current directory).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=None,
        help="Minimum required package coverage percentage (0-100). Exits 1 if below threshold.",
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
        report = analyze_paths(args.paths)
    except FileNotFoundError as exc:
        print(f"typecov error: {exc}", file=sys.stderr)
        return 2
    except SyntaxError as exc:
        print(f"typecov syntax error in {exc.filename}:{exc.lineno}: {exc.msg}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(format_json(report))
    else:
        print(format_text(report))

    if args.min_coverage is not None and report.coverage_percent < args.min_coverage:
        return 1
    return 0
