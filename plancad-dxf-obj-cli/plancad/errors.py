"""Custom exceptions for PlanCAD."""


class PlanCADError(Exception):
    """Base exception for all PlanCAD errors."""


class ParseError(PlanCADError):
    """Raised when input JSON cannot be parsed or has invalid structure."""


class ValidationError(PlanCADError):
    """Raised when parsed floorplan data fails semantic or geometric validation."""


class ExportError(PlanCADError):
    """Raised when exporting to DXF or OBJ fails."""
