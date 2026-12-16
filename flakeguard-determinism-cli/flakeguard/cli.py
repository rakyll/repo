"""Command-line interface for FlakeGuard."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from flakeguard.formatter import format_json, format_text
from flakeguard.scanner import scan_paths


def build_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="flakeguard",
        description="Scan Python test files for flakiness and determinism hazards.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Python files or directories to scan (default: current directory).",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any flakiness hazards are found.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="flakeguard 0.1.0",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Run the FlakeGuard CLI and return an exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    target_paths = [Path(p) for p in args.paths]
    result = scan_paths(target_paths)

    if args.format == "json":
        print(format_json(result))
    else:
        print(format_text(result))

    if result.errors and result.files_scanned == 0:
        return 2

    if args.strict and result.has_hazards:
        return 1

    return 0
