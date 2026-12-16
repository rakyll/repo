"""Command-line interface for PlanDiff."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from plandiff.diff import RegressionConfig, diff_plans
    from plandiff.formatters import format_json, format_markdown, format_svg
    from plandiff.schema import SchemaError, load_floorplan
else:
    from .diff import RegressionConfig, diff_plans
    from .formatters import format_json, format_markdown, format_svg
    from .schema import SchemaError, load_floorplan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plandiff",
        description="Diff two 2D house layout JSON revisions (stdlib-only).",
    )
    parser.add_argument("before", help="Path to baseline (before) floorplan JSON")
    parser.add_argument("after", help="Path to revised (after) floorplan JSON")
    parser.add_argument(
        "-f",
        "--format",
        choices=("json", "markdown", "md", "svg"),
        default="markdown",
        help="Primary output format (default: markdown)",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Write primary output to file instead of stdout",
    )
    parser.add_argument("--json-out", help="Also write JSON diff to this path")
    parser.add_argument("--md-out", help="Also write Markdown summary to this path")
    parser.add_argument("--svg-out", help="Also write SVG diff overlay to this path")

    reg = parser.add_argument_group("regression checks (exit 1 if violated)")
    reg.add_argument(
        "--min-total-area",
        type=float,
        default=None,
        help="Minimum allowed total room area in m^2",
    )
    reg.add_argument(
        "--max-total-area",
        type=float,
        default=None,
        help="Maximum allowed total room area in m^2",
    )
    reg.add_argument(
        "--max-area-loss",
        type=float,
        default=None,
        help="Maximum allowed room area decrease in m^2",
    )
    reg.add_argument(
        "--min-room-area",
        type=float,
        default=None,
        help="Minimum allowed area per room in m^2",
    )
    reg.add_argument(
        "--min-clearance",
        type=float,
        default=None,
        help="Minimum allowed door width and furniture-to-furniture clearance in m",
    )
    return parser


def _write_text(path_str: str, content: str) -> None:
    p = Path(path_str)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        plan_a = load_floorplan(args.before)
        plan_b = load_floorplan(args.after)
    except SchemaError as exc:
        print(f"Schema error: {exc}", file=sys.stderr)
        return 2

    reg_cfg = RegressionConfig(
        min_total_area=args.min_total_area,
        max_total_area=args.max_total_area,
        max_area_loss=args.max_area_loss,
        min_room_area=args.min_room_area,
        min_clearance=args.min_clearance,
    )
    result = diff_plans(plan_a, plan_b, regression_config=reg_cfg)

    renderers = {
        "json": format_json,
        "markdown": format_markdown,
        "md": format_markdown,
        "svg": format_svg,
    }
    primary = renderers[args.format](result)

    if args.output:
        _write_text(args.output, primary)
    else:
        sys.stdout.write(primary)

    if args.json_out:
        _write_text(args.json_out, format_json(result))
    if args.md_out:
        _write_text(args.md_out, format_markdown(result))
    if args.svg_out:
        _write_text(args.svg_out, format_svg(result))

    if result.has_regressions:
        for violation in result.regressions:
            print(f"Regression [{violation.rule}]: {violation.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
