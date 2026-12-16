"""Command-line interface for AsyncGuard."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from asyncguard.reporter import format_report
from asyncguard.scanner import scan_paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="asyncguard",
        description="Static AST-based asyncio bug auditor for Python packages.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Python files or directories to scan (default: current directory).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any asyncio issues are found.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    missing = [p for p in args.paths if not Path(p).exists()]
    if missing:
        for p in missing:
            print(f"asyncguard: path not found: {p}", file=sys.stderr)
        return 2

    result = scan_paths(args.paths)
    print(format_report(result, fmt=args.format))

    if args.strict and result.findings:
        return 1
    return 0
