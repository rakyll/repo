"""Command-line interface for testgap."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from testgap import __version__
from testgap.reporter import format_json, format_text
from testgap.scanner import run_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="testgap",
        description=(
            "Audit Python modules and public functions/classes against "
            "test_*.py files using AST analysis."
        ),
    )
    parser.add_argument(
        "--src",
        action="append",
        dest="src_paths",
        metavar="PATH",
        help="Source directory or file to scan (repeatable; defaults to '.').",
    )
    parser.add_argument(
        "--tests",
        action="append",
        dest="test_paths",
        metavar="PATH",
        help="Test directory or file to scan for test_*.py (defaults to --src).",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        dest="ignore_globs",
        metavar="GLOB",
        help="Glob pattern to ignore (repeatable).",
    )
    parser.add_argument(
        "--no-default-ignores",
        action="store_true",
        help="Disable built-in ignore patterns (.git, __pycache__, .venv, etc.).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=None,
        metavar="PCT",
        help="Minimum required public symbol coverage percentage (0-100).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include per-module breakdown in text output.",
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

    if args.min_coverage is not None and not (0.0 <= args.min_coverage <= 100.0):
        parser.error("--min-coverage must be between 0 and 100")

    src_paths = [Path(p) for p in (args.src_paths or ["."])]
    test_paths = [Path(p) for p in args.test_paths] if args.test_paths else None

    for p in src_paths:
        if not p.exists():
            print(f"testgap: source path does not exist: {p}", file=sys.stderr)
            return 2

    if test_paths:
        for p in test_paths:
            if not p.exists():
                print(f"testgap: test path does not exist: {p}", file=sys.stderr)
                return 2

    report = run_audit(
        src_paths=src_paths,
        test_paths=test_paths,
        ignore_globs=args.ignore_globs,
        use_default_ignores=not args.no_default_ignores,
    )

    if args.output_format == "json":
        print(format_json(report, min_coverage=args.min_coverage))
    else:
        print(
            format_text(
                report,
                min_coverage=args.min_coverage,
                verbose=args.verbose,
            )
        )

    if args.min_coverage is not None and report.coverage_percent < args.min_coverage:
        return 1
    return 0
