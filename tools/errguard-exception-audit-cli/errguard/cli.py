"""Command-line interface for errguard."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from errguard import __version__
from errguard.reporter import format_report
from errguard.scanner import scan_paths


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for errguard."""
    parser = argparse.ArgumentParser(
        prog="errguard",
        description=(
            "Audit Python files and packages for exception-handling anti-patterns."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Target Python file(s) or directory path(s) to scan (default: .).",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="Glob pattern of files or directories to ignore (repeatable).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format: text (default) or json.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the errguard CLI and return exit code (0=clean, 1=findings, 2=error)."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        files, findings = scan_paths(args.paths, ignore_patterns=args.ignore)
    except (FileNotFoundError, SyntaxError, OSError) as exc:
        print(f"errguard: error: {exc}", file=sys.stderr)
        return 2

    report = format_report(findings, files_scanned=len(files), output_format=args.format)
    print(report)
    return 1 if findings else 0
