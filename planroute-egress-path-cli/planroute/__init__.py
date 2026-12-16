"""PlanRoute Egress & Path CLI package."""

from __future__ import annotations

from .analyzer import analyze_floorplan, check_turning_circle
from .errors import ParseError, PlanRouteError, ValidationError
from .graph import build_navigation_graph
from .models import (
    SUPPORTED_UNITS,
    AnalysisConfig,
    AnalysisReport,
    Door,
    EgressPath,
    ExitMarker,
    Finding,
    FloorPlan,
    Furniture,
    NavEdge,
    NavGraph,
    NavNode,
    Room,
    TurningCircleResult,
    Wall,
)
from .parser import load_floorplan, parse_floorplan
from .reporters import format_json_report, format_text_report, render_svg_overlay

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "SUPPORTED_UNITS",
    "AnalysisConfig",
    "AnalysisReport",
    "Door",
    "EgressPath",
    "ExitMarker",
    "Finding",
    "FloorPlan",
    "Furniture",
    "NavEdge",
    "NavGraph",
    "NavNode",
    "ParseError",
    "PlanRouteError",
    "Room",
    "TurningCircleResult",
    "ValidationError",
    "Wall",
    "analyze_floorplan",
    "build_navigation_graph",
    "check_turning_circle",
    "format_json_report",
    "format_text_report",
    "load_floorplan",
    "parse_floorplan",
    "render_svg_overlay",
]
