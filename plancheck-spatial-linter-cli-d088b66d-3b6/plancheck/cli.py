"""Command-line interface for PlanCheck."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from plancheck import __version__
from plancheck.formatter import format_json, format_text
from plancheck.models import FloorplanError, load_floorplan
from plancheck.rules import lint_floorplan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plancheck",
        description=(
            "Validate 2D JSON house/floorplan layouts for spatial defects: "
            "overlapping rooms/furniture, out-of-bounds elements, blocked "
            "doors/windows, and minimum walkway clearances."
        ),
    )
    parser.add_argument(
        "input",
        help="Path to the 2D floorplan JSON file.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format (default: text).",
    )
    parser.add_argument(
        "--min-walkway",
        type=float,
        default=None,
        help="Override minimum walkway clearance threshold (must be > 0).",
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

    if args.min_walkway is not None and args.min_walkway <= 0:
        msg = f"Invalid --min-walkway value: {args.min_walkway} (must be > 0)."
        if args.format == "json":
            print(format_json([], args.input, error=msg))
        else:
            print(f"Error: {msg}", file=sys.stderr)
        return 2

    try:
        floorplan = load_floorplan(args.input)
    except FloorplanError as exc:
        if args.format == "json":
            print(format_json([], args.input, error=str(exc)))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2

    defects = lint_floorplan(floorplan, min_walkway=args.min_walkway)

    if args.format == "json":
        print(format_json(defects, args.input))
    else:
        print(format_text(defects, args.input))

    return 1 if defects else 0
