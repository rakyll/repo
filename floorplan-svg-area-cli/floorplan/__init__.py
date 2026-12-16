"""FloorPlan SVG & Area CLI package."""

from .errors import FloorPlanError, ParseError, ValidationError
from .geometry import compute_area_report, wall_length
from .models import Door, FloorPlan, Furniture, Room, Wall, Window
from .parser import parse_floorplan, parse_json
from .svg_renderer import render_svg
from .validator import validate_floorplan

__all__ = [
    "Door",
    "FloorPlan",
    "FloorPlanError",
    "Furniture",
    "ParseError",
    "Room",
    "ValidationError",
    "Wall",
    "Window",
    "compute_area_report",
    "parse_floorplan",
    "parse_json",
    "render_svg",
    "validate_floorplan",
    "wall_length",
]
