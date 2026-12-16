"""PlanCAD: Stdlib Python 3 CLI for exporting 2D floorplan JSON to DXF and 3D OBJ."""

from .dxf_exporter import export_dxf, export_dxf_with_stats
from .errors import ExportError, ParseError, PlanCADError, ValidationError
from .models import Door, Floorplan, Point2D, Room, Wall, Window
from .obj_exporter import export_obj, export_obj_with_stats
from .parser import parse_floorplan_dict, parse_floorplan_file, parse_floorplan_json
from .summary import build_geometry_summary
from .validator import validate_floorplan

__all__ = [
    "Door",
    "ExportError",
    "Floorplan",
    "ParseError",
    "PlanCADError",
    "Point2D",
    "Room",
    "ValidationError",
    "Wall",
    "Window",
    "build_geometry_summary",
    "export_dxf",
    "export_dxf_with_stats",
    "export_obj",
    "export_obj_with_stats",
    "parse_floorplan_dict",
    "parse_floorplan_file",
    "parse_floorplan_json",
    "validate_floorplan",
]
