"""Command-line interface for BenchGuard Regression CLI."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from . import __version__
from .compare import (
    DEFAULT_METRICS,
    compare_snapshots,
    format_comparison_json,
    format_comparison_text,
)
from .runner import run_benchmark
from .snapshot import format_json, format_jsonl, load_snapshot, save_snapshot


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level ArgumentParser for benchguard."""
    parser = argparse.ArgumentParser(
        prog="benchguard",
        description=(
            "Benchmark Python callables/scripts, save JSON/JSONL baselines, "
            "and detect performance or memory regressions."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # `run` subcommand
    run_parser = subparsers.add_parser(
        "run",
        help="Run a benchmark target and emit/save a snapshot.",
    )
    run_parser.add_argument(
        "target",
        help="Target to benchmark: 'module:callable' or path to a Python script.",
    )
    run_parser.add_argument(
        "--warmup",
        type=int,
        default=1,
        help="Number of warmup iterations before timing (default: 1).",
    )
    run_parser.add_argument(
        "--iterations",
        type=int,
        default=10,
        help="Number of timed iterations (default: 10).",
    )
    run_parser.add_argument(
        "--label",
        default=None,
        help="Optional label for the snapshot (defaults to target).",
    )
    run_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional file path to save the snapshot (.json or .jsonl).",
    )
    run_parser.add_argument(
        "--format",
        choices=("json", "jsonl"),
        default=None,
        help="Output format (default: inferred from --output, or jsonl for stdout).",
    )
    run_parser.add_argument(
        "--append",
        action="store_true",
        help="Append to --output when writing JSONL.",
    )

    # `compare` subcommand
    cmp_parser = subparsers.add_parser(
        "compare",
        help="Compare a baseline snapshot against a current snapshot.",
    )
    cmp_parser.add_argument(
        "baseline",
        help="Path to baseline snapshot (.json or .jsonl).",
    )
    cmp_parser.add_argument(
        "current",
        help="Path to current snapshot (.json or .jsonl).",
    )
    cmp_parser.add_argument(
        "--threshold-pct",
        type=float,
        default=10.0,
        help="Maximum allowed regression percentage before failing (default: 10.0).",
    )
    cmp_parser.add_argument(
        "--metrics",
        default=",".join(DEFAULT_METRICS),
        help=(
            "Comma-separated metric keys to compare "
            f"(default: {','.join(DEFAULT_METRICS)})."
        ),
    )
    cmp_parser.add_argument(
        "--label",
        default=None,
        help="Filter both snapshots by label (useful for multi-line JSONL).",
    )
    cmp_parser.add_argument(
        "--baseline-label",
        default=None,
        help="Override label filter for the baseline snapshot.",
    )
    cmp_parser.add_argument(
        "--current-label",
        default=None,
        help="Override label filter for the current snapshot.",
    )
    cmp_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Comparison output format (default: text).",
    )

    return parser


def _handle_run(args: argparse.Namespace) -> int:
    result = run_benchmark(
        target=args.target,
        warmup=args.warmup,
        iterations=args.iterations,
        label=args.label,
    )

    stdout_fmt = args.format
    if stdout_fmt is None:
        if args.output and args.output.lower().endswith(".json"):
            stdout_fmt = "json"
        else:
            stdout_fmt = "jsonl"

    if args.output:
        save_snapshot(
            result=result,
            path=args.output,
            fmt=args.format,
            append=args.append,
        )

    if stdout_fmt == "json":
        print(format_json(result))
    else:
        print(format_jsonl(result))

    return 0


def _handle_compare(args: argparse.Namespace) -> int:
    b_label = args.baseline_label if args.baseline_label is not None else args.label
    c_label = args.current_label if args.current_label is not None else args.label

    baseline = load_snapshot(args.baseline, label=b_label)
    current = load_snapshot(args.current, label=c_label)

    metrics = [m.strip() for m in args.metrics.split(",") if m.strip()]
    if not metrics:
        raise ValueError("At least one metric must be specified in --metrics")

    comp = compare_snapshots(
        baseline=baseline,
        current=current,
        threshold_pct=args.threshold_pct,
        metrics=metrics,
    )

    if args.format == "json":
        print(format_comparison_json(comp))
    else:
        print(format_comparison_text(comp))

    return 0 if comp.passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "run":
            return _handle_run(args)
        if args.command == "compare":
            return _handle_compare(args)
        parser.error(f"Unknown command: {args.command}")
        return 2
    except (ValueError, KeyError, FileNotFoundError, TypeError, ImportError, AttributeError) as exc:
        print(f"benchguard error: {exc}", file=sys.stderr)
        return 2
