"""Command-line interface for DeadCode Python Audit CLI."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from deadcode import __version__
from deadcode.scanner import Finding, scan_paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deadcode",
        description=(
            "Scan Python packages for unused imports, unreferenced "
            "functions/classes, and orphaned modules."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Files or directories to scan (default: current directory).",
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
        help="Exit with code 1 if any findings are detected.",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="Glob pattern to ignore (can be specified multiple times).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def format_text(findings: Sequence[Finding]) -> str:
    if not findings:
        return "No dead code found."
    lines = [
        f"{item.file}:{item.line}: [{item.type}] {item.message}"
        for item in findings
    ]
    return "\n".join(lines)


def format_json(findings: Sequence[Finding]) -> str:
    counts = {
        "total": len(findings),
        "unused_import": 0,
        "unreferenced_function": 0,
        "unreferenced_class": 0,
        "orphaned_module": 0,
    }
    for item in findings:
        if item.type in counts:
            counts[item.type] += 1

    payload = {
        "findings": [item.to_dict() for item in findings],
        "summary": counts,
    }
    return json.dumps(payload, indent=2)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        findings = scan_paths(args.paths, ignore_patterns=args.ignore)
    except FileNotFoundError as exc:
        print(f"deadcode: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(format_json(findings))
    else:
        print(format_text(findings))

    if args.strict and findings:
        return 1
    return 0
