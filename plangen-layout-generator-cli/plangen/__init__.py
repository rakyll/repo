"""PlanGen Layout Generator CLI package."""

from .errors import InfeasibleLayoutError, PlangenError, SpecValidationError, StrictComplianceError
from .models import (
    Door,
    Footprint,
    LayoutResult,
    LayoutSpec,
    PlacedRoom,
    RoomSpec,
    WallSegment,
    Window,
    parse_spec,
)
from .solver import solve_layout

__all__ = [
    "Door",
    "Footprint",
    "InfeasibleLayoutError",
    "LayoutResult",
    "LayoutSpec",
    "PlacedRoom",
    "PlangenError",
    "RoomSpec",
    "SpecValidationError",
    "StrictComplianceError",
    "WallSegment",
    "Window",
    "parse_spec",
    "solve_layout",
]

__version__ = "0.1.0"
