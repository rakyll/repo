"""Command-line interface for PlanLoad Daylight & HVAC analysis."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from planload.calculator import analyze_floorplan
from planload.errors import PlanLoadError
from planload.models import PlanLoadReport
from planload.parser import load_floorplan
from planload.svg_renderer import render_svg_overlay


def format_summary_table(report: PlanLoadReport) -> str:
    """Format a PlanLoadReport as a human-readable summary table."""
    headers = [
        "Room",
        "Area (m2)",
        "Win (m2)",
        "WFR",
        "Status",
        "Solar (BTU/h)",
        "Heat (BTU/h)",
        "Cool (BTU/h)",
    ]
    rows: list[list[str]] = []
    for r in report.rooms:
        rows.append(
            [
                r.name,
                f"{r.floor_area_m2:.2f}",
                f"{r.window_area_m2:.2f}",
                f"{r.wfr * 100:.1f}%",
                r.daylight_status,
                f"{r.solar_gain_btuh:,.0f}",
                f"{r.heating_load_btuh:,.0f}",
                f"{r.cooling_load_btuh:,.0f}",
            ]
        )

    totals = [
        "TOTAL",
        f"{report.total_floor_area_m2:.2f}",
        f"{report.total_window_area_m2:.2f}",
        f"{report.overall_wfr * 100:.1f}%",
        f"{len(report.under_lit_room_ids)} under-lit",
        f"{report.total_solar_gain_btuh:,.0f}",
        f"{report.total_heating_load_btuh:,.0f}",
        f"{report.total_cooling_load_btuh:,.0f}",
    ]

    all_rows = [headers, *rows, totals]
    widths = [max(len(row[i]) for row in all_rows) for i in range(len(headers))]

    def fmt_row(row: list[str]) -> str:
        parts = []
        for i, cell in enumerate(row):
            if i in (0, 4):
                parts.append(cell.ljust(widths[i]))
            else:
                parts.append(cell.rjust(widths[i]))
        return " | ".join(parts)

    sep = "-+-".join("-" * w for w in widths)
    lines = [
        f"Plan: {report.plan_name} (units={report.units}, scale={report.scale}, "
        f"north={report.north_angle:.1f} deg, min_wfr={report.min_wfr * 100:.1f}%)",
        fmt_row(headers),
        sep,
        *(fmt_row(r) for r in rows),
        sep,
        fmt_row(totals),
    ]
    if report.under_lit_room_ids:
        lines.append(f"Under-lit rooms: {', '.join(report.under_lit_room_ids)}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planload",
        description="Compute room-by-room WFR, solar orientation gains, and HVAC BTU/h loads from floorplan JSON.",
    )
    parser.add_argument("input_json", help="Path to floorplan JSON specification.")
    parser.add_argument(
        "-f",
        "--format",
        choices=("table", "json", "svg"),
        default="table",
        help="Primary stdout output format (default: table).",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Write primary output to file instead of stdout.",
    )
    parser.add_argument(
        "--svg-out",
        help="Optional path to also write SVG heat-overlay output.",
    )
    parser.add_argument(
        "--json-out",
        help="Optional path to also write JSON report output.",
    )
    parser.add_argument(
        "--min-wfr",
        type=float,
        default=0.10,
        help="Minimum window-to-floor daylight ratio threshold (default: 0.10).",
    )
    parser.add_argument(
        "--north-angle",
        type=float,
        default=None,
        help="Override floorplan north_angle in degrees clockwise from top-of-plan.",
    )
    parser.add_argument(
        "--heat-metric",
        choices=("cooling", "heating", "peak", "wfr"),
        default="cooling",
        help="Metric used to color rooms in SVG heat-overlay (default: cooling).",
    )
    parser.add_argument(
        "--fail-under-lit",
        action="store_true",
        help="Exit with code 2 if any room is flagged as under-lit.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        spec = load_floorplan(args.input_json)
        report = analyze_floorplan(
            spec,
            min_wfr=args.min_wfr,
            north_angle_override=args.north_angle,
        )

        json_text: str | None = None
        svg_text: str | None = None

        if args.format == "json" or args.json_out:
            json_text = json.dumps(report.to_dict(), indent=2)
        if args.format == "svg" or args.svg_out:
            svg_text = render_svg_overlay(spec, report, heat_metric=args.heat_metric)

        if args.format == "json":
            primary_output = json_text or ""
        elif args.format == "svg":
            primary_output = svg_text or ""
        else:
            primary_output = format_summary_table(report)

        if args.output:
            Path(args.output).write_text(primary_output + "\n", encoding="utf-8")
        else:
            print(primary_output)

        if args.json_out and json_text is not None:
            Path(args.json_out).write_text(json_text + "\n", encoding="utf-8")
        if args.svg_out and svg_text is not None:
            Path(args.svg_out).write_text(svg_text + "\n", encoding="utf-8")

        if args.fail_under_lit and report.under_lit_room_ids:
            return 2
        return 0
    except PlanLoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return exc.exit_code
