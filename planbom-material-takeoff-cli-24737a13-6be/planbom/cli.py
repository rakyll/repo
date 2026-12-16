"""Command-line interface for planbom."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

from . import __version__
from .catalog import CatalogError, build_bom_report, load_catalog
from .parser import FloorplanParseError, load_floorplan
from .reporters import render_report
from .takeoff import compute_takeoff


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="planbom",
        description="Compute material takeoffs and BOM cost estimates from 2D JSON floorplans.",
    )
    parser.add_argument(
        "floorplan",
        help="Path to the input 2D JSON floorplan file.",
    )
    parser.add_argument(
        "-c",
        "--catalog",
        default=None,
        help="Optional path to a JSON unit-price catalog file.",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=["json", "csv", "md", "markdown"],
        default="json",
        help="Output report format (default: json).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional output file path (defaults to stdout).",
    )
    parser.add_argument(
        "--ceiling-height",
        type=float,
        default=None,
        help="Override ceiling height in meters (default: floorplan value or 2.7m).",
    )
    parser.add_argument(
        "--door-height",
        type=float,
        default=None,
        help="Override default door height in meters (default: floorplan value or 2.1m).",
    )
    parser.add_argument(
        "--window-height",
        type=float,
        default=None,
        help="Override default window height in meters (default: floorplan value or 1.2m).",
    )
    parser.add_argument(
        "--waste-pct",
        type=float,
        default=None,
        help="Override flooring waste percentage (e.g. 10 for 10%%).",
    )
    parser.add_argument(
        "--wall-sides",
        type=int,
        default=None,
        help="Override number of painted wall sides (default: floorplan value or 1).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entrypoint returning exit status code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        plan = load_floorplan(args.floorplan)
        catalog = load_catalog(args.catalog) if args.catalog else None
    except (FloorplanParseError, CatalogError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    takeoff = compute_takeoff(
        plan,
        ceiling_height_m=args.ceiling_height,
        door_height_m=args.door_height,
        window_height_m=args.window_height,
        waste_pct=args.waste_pct,
        wall_sides=args.wall_sides,
    )
    report = build_bom_report(takeoff, catalog)
    rendered = render_report(report, args.format)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)

    return 0
