"""PlanDiff: stdlib-only Python 3 CLI for diffing 2D house layout JSON revisions."""

from .diff import DiffResult, diff_plans
from .formatters import format_json, format_markdown, format_svg
from .schema import FloorPlan, SchemaError, parse_floorplan

__all__ = [
    "DiffResult",
    "FloorPlan",
    "SchemaError",
    "diff_plans",
    "format_json",
    "format_markdown",
    "format_svg",
    "parse_floorplan",
]
