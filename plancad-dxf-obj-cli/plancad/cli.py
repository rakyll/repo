"""Command-line interface for PlanCAD."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

from .dxf_exporter import export_dxf_with_stats
from .errors import PlanCADError
from .obj_exporter import export_obj_with_stats
from .parser import parse_floorplan_file
from .summary import build_geometry_summary
from .validator import validate_floorplan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plancad",
        description="Export 2D house layout JSON specs to CAD-ready ASCII DXF and 3D Wavefront OBJ.",
    )
    parser.add_argument(
        "input",
        help="Path to floorplan JSON file, or '-' to read from stdin.",
    )
    parser.add_argument(
        "--format",
        choices=("dxf", "obj"),
        default="dxf",
        help="Output format: 'dxf' (2D CAD) or 'obj' (3D extruded mesh). Default: dxf.",
    )
    parser.add_argument(
        "--wall-height",
        type=float,
        default=2.8,
        help="Default wall extrusion height for 3D OBJ export (default: 2.8).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="Output file path, or '-' for stdout (default: '-').",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output JSON geometry summary to stdout (and write geometry to -o if specified).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.wall_height <= 0:
        print(f"Error: --wall-height must be positive, got {args.wall_height}", file=sys.stderr)
        return 1

    try:
        floorplan = parse_floorplan_file(args.input)
        validate_floorplan(floorplan)

        if args.format == "dxf":
            exported_text, export_stats = export_dxf_with_stats(floorplan)
        else:
            exported_text, export_stats = export_obj_with_stats(
                floorplan, wall_height=args.wall_height
            )

        if args.output != "-":
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(exported_text, encoding="utf-8")

        if args.json:
            summary = build_geometry_summary(
                floorplan=floorplan,
                export_format=args.format,
                wall_height=args.wall_height,
                export_stats=export_stats,
            )
            sys.stdout.write(json.dumps(summary, indent=2) + "\n")
        elif args.output == "-":
            sys.stdout.write(exported_text)

    except PlanCADError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"I/O Error: {exc}", file=sys.stderr)
        return 1

    return 0
