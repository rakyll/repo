"""PlanCheck: Stdlib-only 2D JSON floorplan spatial linter CLI."""

__version__ = "0.1.0"

from plancheck.models import Defect, Floorplan, Furniture, Opening, Room
from plancheck.rules import lint_floorplan

__all__ = [
    "__version__",
    "Defect",
    "Floorplan",
    "Furniture",
    "Opening",
    "Room",
    "lint_floorplan",
]
