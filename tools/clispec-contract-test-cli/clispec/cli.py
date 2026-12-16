"""Command-line interface for clispec."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from clispec import __version__
from clispec.reporter import format_json, format_text
from clispec.runner import SuiteError, load_suite, run_suite


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clispec",
        description="Run declarative JSON black-box contract tests against CLI tools.",
    )
    parser.add_argument(
        "suite",
        help="Path to the JSON contract test suite file.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output report format (default: text).",
    )
    parser.add_argument(
        "--filter",
        dest="name_filter",
        default=None,
        help="Only run test cases whose name contains this substring.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Default per-case timeout in seconds (overrides built-in 10s default).",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop executing remaining cases after the first failure.",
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
        suite = load_suite(args.suite)
        result = run_suite(
            suite,
            default_timeout=args.timeout,
            name_filter=args.name_filter,
            fail_fast=args.fail_fast,
        )
    except SuiteError as exc:
        print(f"clispec error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(format_json(result))
    else:
        print(format_text(result))

    return result.exit_code
