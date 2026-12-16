"""CLI entrypoint for envprobe."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .probes import run_profile_probes
from .profiles import BUILTIN_PROFILES, get_builtin_profile, load_spec_file
from .report import format_json_report, format_text_report, summarize_results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="envprobe",
        description="Probe local dev/CI runtimes, disk/cache bloat, and writable paths.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--profile",
        default="default",
        choices=sorted(BUILTIN_PROFILES),
        help="Built-in probe profile to run (default: default).",
    )
    parser.add_argument(
        "--spec",
        type=Path,
        default=None,
        help="Path to a declarative JSON spec file (overrides --profile).",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        default="text",
        choices=("text", "json"),
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (e.g. optional runtimes missing, cache bloat) as failures.",
    )
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path("."),
        help="Base directory for relative writable and cache paths (default: .).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="Timeout in seconds per runtime version probe (default: 5.0).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.spec is not None:
            profile = load_spec_file(args.spec)
        else:
            profile = get_builtin_profile(args.profile)
    except (OSError, ValueError) as exc:
        print(f"envprobe error: {exc}", file=sys.stderr)
        return 1

    results = run_profile_probes(
        profile,
        base_dir=args.base_dir,
        timeout_sec=args.timeout,
    )
    summary = summarize_results(results, strict=args.strict)

    if args.output_format == "json":
        print(format_json_report(profile.name, results, strict=args.strict))
    else:
        print(format_text_report(profile.name, results, strict=args.strict))

    return 0 if summary["ready"] else 1
