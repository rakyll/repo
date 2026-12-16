"""Command-line interface for planroute."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .analyzer import analyze_floorplan
from .errors import PlanRouteError
from .models import AnalysisConfig
from .parser import load_floorplan
from .reporters import format_json_report, format_text_report, render_svg_overlay


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid float: {value!r}") from exc
    if parsed <= 0.0:
        raise argparse.ArgumentTypeError(f"value must be > 0, got {parsed}")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planroute",
        description="Analyze 2D JSON floorplans for walkable egress paths, fire code limits, and ADA clearances.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")
    analyze_p = subparsers.add_parser(
        "analyze",
        help="Analyze a 2D JSON floorplan for egress routes and ADA compliance.",
    )
    analyze_p.add_argument("input", help="Path to input floorplan JSON file.")
    analyze_p.add_argument(
        "--format",
        choices=("text", "json", "svg"),
        default="text",
        help="Primary output format printed to stdout (or --out). Default: text.",
    )
    analyze_p.add_argument("--out", help="Write primary output to this file path.")
    analyze_p.add_argument("--json-out", help="Additionally write JSON report to this path.")
    analyze_p.add_argument("--svg-out", help="Additionally write annotated SVG overlay to this path.")
    analyze_p.add_argument(
        "--min-door-width",
        type=_positive_float,
        default=0.815,
        help="Minimum clear door width in meters (default: 0.815).",
    )
    analyze_p.add_argument(
        "--min-corridor-width",
        type=_positive_float,
        default=0.915,
        help="Minimum clear corridor width in meters (default: 0.915).",
    )
    analyze_p.add_argument(
        "--max-dead-end",
        type=_positive_float,
        default=6.0,
        help="Maximum dead-end corridor length in meters (default: 6.0).",
    )
    analyze_p.add_argument(
        "--turning-diameter",
        type=_positive_float,
        default=1.5,
        help="Required wheelchair turning circle diameter in meters (default: 1.5).",
    )
    analyze_p.add_argument(
        "--max-egress-distance",
        type=_positive_float,
        default=None,
        help="Optional maximum allowed egress travel distance in meters.",
    )
    analyze_p.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 2 when any compliance findings are detected.",
    )
    return parser


def _normalize_argv(argv: Sequence[str] | None) -> list[str]:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] not in {"analyze", "-h", "--help", "--version"} and not args[0].startswith("-"):
        return ["analyze", *args]
    return args


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    norm_args = _normalize_argv(argv)
    if not norm_args:
        parser.print_help()
        return 0

    args = parser.parse_args(norm_args)
    if args.command != "analyze":
        parser.print_help()
        return 0

    try:
        plan = load_floorplan(args.input)
        config = AnalysisConfig(
            min_door_width_m=args.min_door_width,
            min_corridor_width_m=args.min_corridor_width,
            max_dead_end_m=args.max_dead_end,
            turning_circle_diameter_m=args.turning_diameter,
            max_egress_distance_m=args.max_egress_distance,
        )
        report = analyze_floorplan(plan, config=config)
    except PlanRouteError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        primary = format_json_report(report)
    elif args.format == "svg":
        primary = render_svg_overlay(plan, report)
    else:
        primary = format_text_report(report)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(primary + "\n", encoding="utf-8")
    else:
        print(primary)

    if args.json_out:
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(format_json_report(report) + "\n", encoding="utf-8")

    if args.svg_out:
        sp = Path(args.svg_out)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(render_svg_overlay(plan, report) + "\n", encoding="utf-8")

    if args.strict and not report.passed:
        return 2
    return 0
