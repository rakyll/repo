"""Command-line interface for MutatePy."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Sequence

from mutatepy.mutator import ALL_CATEGORIES, MutationCategory
from mutatepy.runner import run_mutation_testing


def _parse_categories(raw: str | None) -> tuple[MutationCategory, ...]:
    if not raw:
        return ALL_CATEGORIES
    by_value = {cat.value: cat for cat in ALL_CATEGORIES}
    selected: list[MutationCategory] = []
    for item in raw.split(","):
        token = item.strip()
        if not token:
            continue
        if token not in by_value:
            valid = ", ".join(by_value.keys())
            raise argparse.ArgumentTypeError(
                f"Invalid operator category '{token}'. Choose from: {valid}"
            )
        cat = by_value[token]
        if cat not in selected:
            selected.append(cat)
    if not selected:
        return ALL_CATEGORIES
    return tuple(selected)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mutatepy",
        description=(
            "Stdlib Python 3 AST mutation testing CLI against unittest suites "
            "in isolated temporary copies."
        ),
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target Python file or directory to mutate (default: '.').",
    )
    parser.add_argument(
        "-r",
        "--root",
        default=None,
        help="Project root directory to copy into isolated temp workspace.",
    )
    parser.add_argument(
        "-s",
        "--tests",
        default=None,
        help="Unittest directory or test file path (default: 'tests' if present, else '.').",
    )
    parser.add_argument(
        "-p",
        "--pattern",
        default="test*.py",
        help="Unittest discovery filename pattern (default: 'test*.py').",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Glob pattern(s) to exclude from mutation (repeatable).",
    )
    parser.add_argument(
        "-o",
        "--operators",
        default=None,
        help=(
            "Comma-separated mutation categories: "
            "comparison,arithmetic,boolean,return-None (default: all)."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Per-mutant unittest timeout in seconds (default: 5.0).",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output report format: text or json (default: text).",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Minimum required mutation score percentage (0-100). Exits 1 if below.",
    )
    parser.add_argument(
        "--skip-baseline",
        action="store_true",
        help="Skip baseline unittest run before executing mutants.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0")
    if args.min_score is not None and not (0.0 <= args.min_score <= 100.0):
        parser.error("--min-score must be between 0 and 100")

    try:
        categories = _parse_categories(args.operators)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    target_path = Path(args.target).resolve()
    if not target_path.exists():
        print(f"Error: target path does not exist: {args.target}", file=sys.stderr)
        return 2

    if args.root is not None:
        root_dir = Path(args.root).resolve()
    else:
        cwd = Path.cwd().resolve()
        if args.tests is not None:
            tests_candidate = Path(args.tests).resolve()
            root_dir = Path(os.path.commonpath([str(target_path), str(tests_candidate)]))
        elif target_path.is_file():
            root_dir = cwd if cwd in target_path.parents or cwd == target_path.parent else target_path.parent
        else:
            root_dir = target_path

    if args.tests is not None:
        tests_path = Path(args.tests).resolve()
    else:
        default_tests = root_dir / "tests"
        tests_path = default_tests if default_tests.exists() else root_dir

    if not tests_path.exists():
        print(f"Error: tests path does not exist: {tests_path}", file=sys.stderr)
        return 2

    try:
        report = run_mutation_testing(
            root_dir=root_dir,
            target_path=target_path,
            tests_path=tests_path,
            categories=categories,
            timeout=args.timeout,
            pattern=args.pattern,
            exclude_patterns=args.exclude,
            skip_baseline=args.skip_baseline,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(report.format_json())
    else:
        print(report.format_text())

    if not report.baseline_passed:
        return 1

    if args.min_score is not None and report.score < args.min_score:
        return 1

    return 0
