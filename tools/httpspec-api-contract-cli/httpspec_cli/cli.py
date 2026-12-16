"""Command-line interface for httpspec."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from . import __version__
from .reporter import format_report
from .runner import SuiteResult, load_suite, run_suite


def _parse_var_pairs(raw_vars: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in raw_vars:
        if "=" not in item:
            raise ValueError(f"Invalid --var format {item!r}; expected KEY=VALUE")
        key, val = item.split("=", 1)
        if not key:
            raise ValueError(f"Invalid --var key in {item!r}")
        parsed[key] = val
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="httpspec",
        description="Execute declarative JSON HTTP contract suites using Python stdlib.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a JSON HTTP contract suite")
    run_parser.add_argument("suite", help="Path to the JSON contract suite file")
    run_parser.add_argument(
        "--base-url",
        dest="base_url",
        default=None,
        help="Override suite base_url (e.g. http://127.0.0.1:8080)",
    )
    run_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output report format (default: text)",
    )
    run_parser.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Set or override a suite variable (can be repeated)",
    )
    run_parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Override default request timeout in seconds",
    )
    run_parser.add_argument(
        "--bail",
        action="store_true",
        help="Stop executing remaining contracts after the first failure",
    )

    validate_parser = subparsers.add_parser(
        "validate", help="Validate suite JSON syntax and required structure"
    )
    validate_parser.add_argument("suite", help="Path to the JSON contract suite file")
    validate_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text)",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        try:
            suite = load_suite(args.suite)
            contracts = suite.get("contracts") if "contracts" in suite else suite.get("steps")
            if not isinstance(contracts, list):
                raise ValueError("Suite must define a 'contracts' array")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            if args.format == "json":
                print(json.dumps({"valid": False, "error": str(exc)}, indent=2))
            else:
                print(f"INVALID: {exc}", file=sys.stderr)
            return 1

        if args.format == "json":
            print(
                json.dumps(
                    {
                        "valid": True,
                        "suite_name": suite.get("name") or "Unnamed Contract Suite",
                        "contract_count": len(contracts),
                    },
                    indent=2,
                )
            )
        else:
            print(
                f"VALID: {suite.get('name') or 'Unnamed Contract Suite'} ({len(contracts)} contract(s))"
            )
        return 0

    if args.command == "run":
        try:
            var_overrides = _parse_var_pairs(args.var)
            suite = load_suite(args.suite)
            result = run_suite(
                suite=suite,
                base_url_override=args.base_url,
                var_overrides=var_overrides,
                timeout_override=args.timeout,
                bail=args.bail,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            err_result = SuiteResult(
                suite_name=args.suite,
                base_url=args.base_url,
                passed=False,
                total=0,
                passed_count=0,
                failed_count=0,
                duration_ms=0.0,
                error=str(exc),
            )
            print(format_report(err_result, args.format))
            return 1

        print(format_report(result, args.format))
        return 0 if result.passed else 1

    return 1
