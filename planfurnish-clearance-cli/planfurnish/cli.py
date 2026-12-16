"""Command-line interface for PlanFurnish Clearance CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from .catalog import Catalog
from .clearance import check_clearance
from .models import Layout, Violation
from .placer import auto_place
from .svg_renderer import render_svg


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planfurnish",
        description="Place and validate room-typed furniture on 2D JSON floorplans.",
    )
    parser.add_argument("layout", help="Path to input 2D floorplan JSON file.")
    parser.add_argument("--catalog", help="Path to JSON furniture catalog file.")
    parser.add_argument(
        "--auto-place",
        action="store_true",
        help="Auto-place matching catalog furniture into rooms before validating.",
    )
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="Clear existing furniture before auto-placing.",
    )
    parser.add_argument(
        "--items",
        help="Comma-separated catalog item IDs to place when --auto-place is enabled.",
    )
    parser.add_argument(
        "--min-clearance",
        type=float,
        default=None,
        help="Minimum walkway/clearance override (defaults to layout min_walkway).",
    )
    parser.add_argument("--out-json", help="Path to write updated 2D JSON layout.")
    parser.add_argument("--out-svg", help="Path to write annotated SVG floorplan.")
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Clearance violation report format (default: text).",
    )
    parser.add_argument("--out-report", help="Optional path to write the violation report.")
    return parser


def format_report(
    violations: list[Violation],
    unplaced: list[str],
    fmt: str,
    effective_min: float,
    units: str,
) -> str:
    if fmt == "json":
        payload = {
            "status": "fail" if violations else "pass",
            "violation_count": len(violations),
            "min_clearance": effective_min,
            "units": units,
            "unplaced_items": unplaced,
            "violations": [v.to_dict() for v in violations],
        }
        return json.dumps(payload, indent=2) + "\n"

    lines: list[str] = []
    if unplaced:
        lines.append(f"Unplaced items ({len(unplaced)}): " + ", ".join(unplaced))
    if not violations:
        lines.append(f"PASS: 0 clearance violations (min_clearance={effective_min}{units}).")
    else:
        lines.append(
            f"FAIL: {len(violations)} clearance violation(s) "
            f"(min_clearance={effective_min}{units}):"
        )
        for idx, v in enumerate(violations, start=1):
            lines.append(f"  {idx}. [{v.code}] {v.message}")
    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    with open(args.layout, "r", encoding="utf-8") as f:
        layout_data = json.load(f)
    layout = Layout.from_dict(layout_data)

    catalog: Optional[Catalog] = None
    if args.catalog:
        catalog = Catalog.from_file(args.catalog)

    if args.auto_place and catalog is None:
        parser.error("--auto-place requires --catalog")

    unplaced: list[str] = []
    if args.auto_place and catalog is not None:
        item_ids = [s.strip() for s in args.items.split(",") if s.strip()] if args.items else None
        layout, unplaced = auto_place(
            layout,
            catalog,
            item_ids=item_ids,
            min_clearance=args.min_clearance,
            replace_existing=args.replace_existing,
        )

    effective_min = layout.min_walkway if args.min_clearance is None else float(args.min_clearance)
    violations = check_clearance(layout, min_clearance=effective_min, catalog=catalog)

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(layout.to_dict(), f, indent=2)
            f.write("\n")

    if args.out_svg:
        Path(args.out_svg).parent.mkdir(parents=True, exist_ok=True)
        svg = render_svg(layout, violations=violations)
        with open(args.out_svg, "w", encoding="utf-8") as f:
            f.write(svg)

    report = format_report(violations, unplaced, args.format, effective_min, layout.units)
    if args.out_report:
        Path(args.out_report).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out_report, "w", encoding="utf-8") as f:
            f.write(report)
    sys.stdout.write(report)

    return 1 if violations else 0
