"""Command-line interface for the floorplan compiler."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .errors import FloorPlanError
from .geometry import compute_area_report
from .parser import parse_json
from .svg_renderer import render_svg
from .validator import validate_floorplan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="floorplan",
        description="Compile declarative JSON floorplan specs into dimensioned 2D SVGs and area reports.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Input JSON spec file path, or '-' to read from stdin (default: -).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="Output file path, or '-' to write to stdout (default: -).",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("svg", "json", "report"),
        default="svg",
        help="Output format: svg, normalized json, or area report (default: svg).",
    )
    parser.add_argument(
        "--px-per-unit",
        type=float,
        default=60.0,
        help="SVG scale in pixels per floorplan unit (default: 60.0).",
    )
    parser.add_argument(
        "--no-dimensions",
        action="store_true",
        help="Omit dimension lines from SVG output.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate input spec without writing output.",
    )
    return parser


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text(encoding="utf-8")


def _write_output(path: str, content: str) -> None:
    if path == "-":
        sys.stdout.write(content)
        return
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        raw_text = _read_input(args.input)
        plan = parse_json(raw_text)
        validate_floorplan(plan)

        if args.validate_only:
            return 0

        if args.format == "svg":
            output = render_svg(
                plan,
                pixels_per_unit=args.px_per_unit,
                show_dimensions=not args.no_dimensions,
            )
        elif args.format == "json":
            output = json.dumps(plan.to_dict(), indent=2) + "\n"
        else:
            output = json.dumps(compute_area_report(plan), indent=2) + "\n"

        _write_output(args.output, output)
        return 0
    except FloorPlanError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return exc.exit_code
    except OSError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
