"""Command-line interface for pymetrics."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from pymetrics import __version__
from pymetrics.reporter import format_json, format_text
from pymetrics.scanner import Thresholds, run_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pymetrics",
        description=(
            "Audit Python functions for cyclomatic complexity, max nesting depth, "
            "parameter count, and LOC using AST analysis."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        metavar="PATH",
        help="Files or directories to scan (defaults to '.').",
    )
    parser.add_argument(
        "--max-cc",
        type=int,
        default=10,
        metavar="N",
        help="Maximum allowed cyclomatic complexity (default: 10).",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=4,
        metavar="N",
        help="Maximum allowed nesting depth (default: 4).",
    )
    parser.add_argument(
        "--max-params",
        type=int,
        default=5,
        metavar="N",
        help="Maximum allowed parameter count (default: 5).",
    )
    parser.add_argument(
        "--max-loc",
        type=int,
        default=50,
        metavar="N",
        help="Maximum allowed lines of code per function (default: 50).",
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
        "-v",
        "--verbose",
        action="store_true",
        help="Include all analyzed functions in text output.",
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

    if args.max_cc < 1:
        parser.error("--max-cc must be >= 1")
    if args.max_depth < 0:
        parser.error("--max-depth must be >= 0")
    if args.max_params < 0:
        parser.error("--max-params must be >= 0")
    if args.max_loc < 1:
        parser.error("--max-loc must be >= 1")

    target_paths = [Path(p) for p in args.paths]
    for p in target_paths:
        if not p.exists():
            print(f"pymetrics: path does not exist: {p}", file=sys.stderr)
            return 2

    thresholds = Thresholds(
        max_cc=args.max_cc,
        max_depth=args.max_depth,
        max_params=args.max_params,
        max_loc=args.max_loc,
    )

    report = run_audit(
        paths=target_paths,
        thresholds=thresholds,
        ignore_globs=args.ignore_globs,
        use_default_ignores=not args.no_default_ignores,
    )

    if args.output_format == "json":
        print(format_json(report))
    else:
        print(format_text(report, verbose=args.verbose))

    return 0 if report.passed else 1
