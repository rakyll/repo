"""PlanFurnish Clearance CLI — 2D floorplan furniture placement and clearance validation."""

__version__ = "0.1.0"

from .models import (
    CatalogItem,
    FurnitureItem,
    Layout,
    Opening,
    Rect,
    Room,
    Violation,
)

__all__ = [
    "__version__",
    "CatalogItem",
    "FurnitureItem",
    "Layout",
    "Opening",
    "Rect",
    "Room",
    "Violation",
]
